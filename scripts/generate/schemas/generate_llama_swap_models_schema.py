"""Generate a JSON Schema snapshot of llama-swap's /v1/models contract.

This is a one-shot, manually-run tool, not part of the generate pipeline: the
llama-swap source tree lives outside this repository (a local checkout passed
via --source), so CI cannot regenerate this artifact. Re-run manually after
bumping the reference llama-swap checkout and diff the output against
filomesa/usecase/chat/list_models.py and
filomesa/domain/value_objects/model_metadata.py.

Three distinct contracts are extracted, kept as separate $defs so they are
never confused with one another:

- ``modelRecord``: top-level JSON response fields of internal/server/api.go,
  parsed the same way as generate_llama_swap_performance_schema.py (Go
  struct -> json tag). ``map[string]any`` fields (architecture, capabilities,
  meta) are recorded as opaque objects; their actual nested shape is not a
  static struct and is covered by the renderer contract below instead.
- ``ModelCapConfig``: YAML input fields of internal/config/model_config.go,
  the admin-facing config schema. These use ``yaml:"..."`` tags, a distinct
  namespace from the JSON response tags above, so they are parsed and stored
  separately even though both come from struct field tags.
- ``renderCapabilities``: the nested output keys that internal/server/api.go's
  renderCapabilities() function writes into the ``architecture``/
  ``capabilities`` maps (e.g. capabilities["vision"]), plus the boolean
  condition (as literal Go source text) that gates each key. Since these
  keys live inside map[string]any assignments rather than a struct
  definition, they cannot be parsed by the struct-tag extractor above; this
  requires walking assignment_statement/index_expression nodes in the
  function body instead.

Parses Go source with tree-sitter-go rather than regex for the same reason
generate_llama_swap_performance_schema.py does: struct/function body
boundaries are syntax-tree constructs a regex scanner would misparse.

The output records the llama-swap source commit hash it was generated from
(_meta.source_repo_commit), so drift between this snapshot and a newer
llama-swap release is visible by diffing that hash rather than only trusting
prose comments.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import tree_sitter_go
from tree_sitter import Language, Node, Parser

from scripts.packages.git_metadata import git_commit_hash as _git_commit_hash

_GO_LANGUAGE = Language(tree_sitter_go.language())

_GO_TO_JSON_SCHEMA_TYPE = {
    "int": "integer",
    "int64": "integer",
    "uint64": "integer",
    "float64": "number",
    "string": "string",
    "bool": "boolean",
}

# regex: justified - extracts the field name from a Go struct `json:"..."` tag
_JSON_TAG_RE = re.compile(r'json:"([^",]+)')
# regex: justified - extracts the field name from a Go struct `yaml:"..."` tag
_YAML_TAG_RE = re.compile(r'yaml:"([^",]+)')


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8")


def _tag_name(raw_string_literal_node: Node, source: bytes, tag_re: re.Pattern[str]) -> str | None:
    match = tag_re.search(_node_text(raw_string_literal_node, source))
    return match.group(1) if match else None


def _type_node_to_schema(node: Node, source: bytes, known_structs: frozenset[str]) -> dict[str, Any]:
    if node.type == "pointer_type":
        element_node = next(child for child in node.children if child.type not in ("*",))
        return _type_node_to_schema(element_node, source, known_structs)
    if node.type == "slice_type":
        element_node = node.children[-1]
        return {"type": "array", "items": _type_node_to_schema(element_node, source, known_structs)}
    if node.type == "map_type":
        # map[string]any and similar: too dynamic to model as a closed struct.
        # The renderer contract records the actual keys separately.
        return {"type": "object"}
    if node.type == "qualified_type":
        text = _node_text(node, source)
        if text == "time.Time":
            return {"type": "string", "format": "date-time"}
        raise ValueError(f"Unsupported qualified type {text!r}; extend _type_node_to_schema")
    if node.type == "type_identifier":
        name = _node_text(node, source)
        if name in known_structs:
            return {"$ref": f"#/$defs/{name}"}
        if name == "any":
            return {}
        schema_type = _GO_TO_JSON_SCHEMA_TYPE.get(name)
        if schema_type is None:
            raise ValueError(f"Unknown Go type {name!r}; extend _GO_TO_JSON_SCHEMA_TYPE")
        return {"type": schema_type}
    raise ValueError(f"Unsupported Go type node kind {node.type!r}: {_node_text(node, source)!r}")


def _iter_field_declarations(struct_type_node: Node) -> list[Node]:
    field_list = next(child for child in struct_type_node.children if child.type == "field_declaration_list")
    return [child for child in field_list.children if child.type == "field_declaration"]


def _struct_type_declarations(root_node: Node, source: bytes) -> list[tuple[str, Node]]:
    """Return (struct name, struct_type node) pairs for every top-level `type X struct {...}`."""
    results: list[tuple[str, Node]] = []
    for node in root_node.children:
        if node.type != "type_declaration":
            continue
        for type_spec in (c for c in node.children if c.type == "type_spec"):
            name_node = next((c for c in type_spec.children if c.type == "type_identifier"), None)
            struct_node = next((c for c in type_spec.children if c.type == "struct_type"), None)
            if name_node is not None and struct_node is not None:
                results.append((_node_text(name_node, source), struct_node))
    return results


def _field_type_node(field_decl: Node) -> Node | None:
    return next(
        (
            c
            for c in field_decl.children
            if c.type in ("type_identifier", "qualified_type", "slice_type", "map_type", "pointer_type")
        ),
        None,
    )


def parse_go_structs(
    source: bytes, tag_re: re.Pattern[str] = _JSON_TAG_RE, struct_names: frozenset[str] | None = None
) -> dict[str, Any]:
    """Extract JSON Schema field definitions for each top-level `type X struct {...}` block.

    ``tag_re`` selects which struct tag namespace to read (json vs yaml);
    the two namespaces can coexist on the same field but describe distinct
    contracts (wire response shape vs config input shape) so callers pick one.

    ``struct_names`` restricts which structs are resolved into the output,
    while still using every struct in the file to recognize $ref targets.
    Source files here hold unrelated structs (with field types this script
    does not model, e.g. other config sections) alongside the ones this
    task's contract cares about; without a filter, parsing the whole file
    would fail on those unrelated fields.
    """
    parser = Parser(_GO_LANGUAGE)
    tree = parser.parse(source)

    struct_decls = _struct_type_declarations(tree.root_node, source)
    known_structs = frozenset(name for name, _ in struct_decls)
    wanted_names = known_structs if struct_names is None else struct_names

    structs: dict[str, Any] = {}
    for struct_name, struct_type_node in struct_decls:
        if struct_name not in wanted_names:
            continue
        properties: dict[str, Any] = {}
        required: list[str] = []
        for field_decl in _iter_field_declarations(struct_type_node):
            tag_node = next((c for c in field_decl.children if c.type == "raw_string_literal"), None)
            if tag_node is None:
                continue  # untagged fields are not part of the contract
            tag_value = _tag_name(tag_node, source, tag_re)
            if tag_value is None or tag_value == "-":
                continue
            type_node = _field_type_node(field_decl)
            if type_node is None:
                raise ValueError(f"Could not find a type node for field tagged {tag_value!r} in {struct_name}")
            properties[tag_value] = _type_node_to_schema(type_node, source, known_structs)
            required.append(tag_value)
        structs[struct_name] = {
            "type": "object",
            "properties": properties,
            "required": required,
        }
    return structs


def _find_function(root_node: Node, source: bytes, function_name: str) -> Node:
    for node in root_node.children:
        if node.type != "function_declaration":
            continue
        name_node = next((c for c in node.children if c.type == "identifier"), None)
        if name_node is not None and _node_text(name_node, source) == function_name:
            return node
    raise ValueError(f"Function {function_name!r} not found")


def _string_literal_content(node: Node, source: bytes) -> str | None:
    if node.type != "interpreted_string_literal":
        return None
    content_node = next((c for c in node.children if c.type == "interpreted_string_literal_content"), None)
    return _node_text(content_node, source) if content_node is not None else ""


def _map_key_assignment_entry(
    stmt: Node, source: bytes, map_var_names: frozenset[str], conditions: list[str]
) -> dict[str, Any] | None:
    """Return a {map, key, condition} entry if `stmt` is a `<map_var>["key"] = value` assignment."""
    lhs = next((c for c in stmt.children if c.type == "expression_list"), None)
    if lhs is None:
        return None
    index_expr = next((c for c in lhs.children if c.type == "index_expression"), None)
    if index_expr is None:
        return None
    base_node = index_expr.children[0]
    if base_node.type != "identifier" or _node_text(base_node, source) not in map_var_names:
        return None
    key_node = next((c for c in index_expr.children if c.type == "interpreted_string_literal"), None)
    if key_node is None:
        return None
    return {
        "map": _node_text(base_node, source),
        "key": _string_literal_content(key_node, source),
        "condition": " && ".join(conditions) if conditions else None,
    }


def _if_statement_branch(stmt: Node, source: bytes) -> tuple[str, Node | None]:
    """Return (condition source text, nested block node) for an if_statement."""
    condition_node = next((c for c in stmt.children if c.type not in ("if", "block", "else")), None)
    condition_text = _node_text(condition_node, source) if condition_node is not None else "<unknown>"
    inner_block = next((c for c in stmt.children if c.type == "block"), None)
    return condition_text, inner_block


def _iter_map_key_assignments(
    block_node: Node, source: bytes, map_var_names: frozenset[str], conditions: list[str]
) -> list[dict[str, Any]]:
    """Walk a function body collecting `<map_var>["key"] = value` assignments.

    Each entry records the accumulated boolean-condition source text of the
    enclosing if_statement chain, so the drift test can assert not just which
    keys exist but under what guard they are populated.
    """
    entries: list[dict[str, Any]] = []
    statement_list = next((c for c in block_node.children if c.type == "statement_list"), None)
    if statement_list is None:
        return entries

    for stmt in statement_list.children:
        if stmt.type == "assignment_statement":
            entry = _map_key_assignment_entry(stmt, source, map_var_names, conditions)
            if entry is not None:
                entries.append(entry)
        elif stmt.type == "if_statement":
            condition_text, inner_block = _if_statement_branch(stmt, source)
            if inner_block is not None:
                entries.extend(
                    _iter_map_key_assignments(inner_block, source, map_var_names, [*conditions, condition_text])
                )
    return entries


def parse_renderer_output_contract(source: bytes, function_name: str, map_var_names: tuple[str, ...]) -> dict[str, Any]:
    """Extract the nested output keys a renderer function writes into map[string]any params.

    Returns one entry per map variable, each a list of {key, condition}
    records in source order (duplicates possible if a key is set under
    multiple disjoint branches; that itself is meaningful drift signal).
    """
    parser = Parser(_GO_LANGUAGE)
    tree = parser.parse(source)
    func_node = _find_function(tree.root_node, source, function_name)
    block_node = next((c for c in func_node.children if c.type == "block"), None)
    if block_node is None:
        raise ValueError(f"Function {function_name!r} has no body")

    all_entries = _iter_map_key_assignments(block_node, source, frozenset(map_var_names), [])

    by_map: dict[str, list[dict[str, Any]]] = {name: [] for name in map_var_names}
    for entry in all_entries:
        by_map[entry["map"]].append({"key": entry["key"], "condition": entry["condition"]})
    return by_map


def build_schema(
    source_dir: Path,
    api_go_relpath: str,
    model_config_go_relpath: str,
) -> dict[str, Any]:
    api_go_source = (source_dir / api_go_relpath).read_bytes()
    model_config_go_source = (source_dir / model_config_go_relpath).read_bytes()

    response_structs = parse_go_structs(
        api_go_source, _JSON_TAG_RE, frozenset({"modelRecord", "modelReasoning", "modelReasoningOption"})
    )
    config_structs = parse_go_structs(model_config_go_source, _YAML_TAG_RE, frozenset({"ModelCapConfig"}))
    renderer_output = parse_renderer_output_contract(api_go_source, "renderCapabilities", ("arch", "capsMap"))

    return {
        "_meta": {
            "description": (
                "JSON Schema snapshot of llama-swap's /v1/models contract, generated from "
                "the Go source via scripts/generate/schemas/generate_llama_swap_models_schema.py. "
                "Manually maintained: re-run after upgrading the reference llama-swap "
                "checkout and diff against list_models.py / model_metadata.py."
            ),
            "source_repo_commit": _git_commit_hash(source_dir),
            "source_files": {
                "response": api_go_relpath,
                "config_input": model_config_go_relpath,
                "renderer": api_go_relpath,
            },
        },
        "$defs": {
            "modelRecord": response_structs["modelRecord"],
            "modelReasoning": response_structs["modelReasoning"],
            "modelReasoningOption": response_structs["modelReasoningOption"],
            "ModelCapConfig": config_structs["ModelCapConfig"],
        },
        "rendererOutput": {
            "function": "renderCapabilities",
            "architecture": renderer_output["arch"],
            "capabilities": renderer_output["capsMap"],
        },
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a JSON Schema snapshot of llama-swap's /v1/models contract.")
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Path to a local llama-swap git checkout (e.g. ~/3rd/llama-swap).",
    )
    parser.add_argument(
        "--api-go",
        default="internal/server/api.go",
        help="Path to api.go relative to --source (default: internal/server/api.go).",
    )
    parser.add_argument(
        "--model-config-go",
        default="internal/config/model_config.go",
        help="Path to model_config.go relative to --source (default: internal/config/model_config.go).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output JSON Schema file path.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    schema = build_schema(args.source, args.api_go, args.model_config_go)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.output} (source commit {schema['_meta']['source_repo_commit']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
