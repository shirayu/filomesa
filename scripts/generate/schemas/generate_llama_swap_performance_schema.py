"""Generate a snapshot of llama-swap's /api/performance contract (v278+ devices + series).

This is a one-shot, manually-run tool, not part of the generate pipeline: the
llama-swap source tree lives outside this repository (a local checkout passed
via --source), so CI cannot regenerate this artifact. Re-run manually after
bumping the reference llama-swap checkout and diff the output against
filomesa/infrastructure/providers/performance_stats.py's parser models.

Parses Go source with tree-sitter-go rather than regex: struct/field
boundaries and nested struct references (e.g. SysStat.NetIO []NetIOStat)
are syntax-tree constructs that a regex-based scanner silently misparses
(this script's first version dropped every GpuStat field this way). Only
the contents of the `json:"..."` tag string are read with a plain regex,
since that is just string content, not Go syntax.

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

# regex: justified - extracts the JSON field name from a Go struct tag like `json:"name,omitempty"`
_JSON_TAG_RE = re.compile(r'json:"([^",]+)')


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8")


def _json_tag_name(raw_string_literal_node: Node, source: bytes) -> str | None:
    match = _JSON_TAG_RE.search(_node_text(raw_string_literal_node, source))
    return match.group(1) if match else None


def _type_node_to_schema(node: Node, source: bytes, known_structs: frozenset[str]) -> dict[str, Any]:
    if node.type == "slice_type":
        # children: '[' ']' <element type>
        element_node = node.children[-1]
        return {"type": "array", "items": _type_node_to_schema(element_node, source, known_structs)}
    if node.type == "qualified_type":
        # e.g. time.Time -> only time.Time is expected/supported here
        text = _node_text(node, source)
        if text == "time.Time":
            return {"type": "string", "format": "date-time"}
        raise ValueError(f"Unsupported qualified type {text!r}; extend _type_node_to_schema")
    if node.type == "type_identifier":
        name = _node_text(node, source)
        if name in known_structs:
            return {"$ref": f"#/$defs/{name}"}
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


def parse_go_structs(source: bytes) -> dict[str, Any]:
    """Extract JSON Schema field definitions for each top-level `type X struct {...}` block."""
    parser = Parser(_GO_LANGUAGE)
    tree = parser.parse(source)

    struct_decls = _struct_type_declarations(tree.root_node, source)
    known_structs = frozenset(name for name, _ in struct_decls)

    structs: dict[str, Any] = {}
    for struct_name, struct_type_node in struct_decls:
        properties: dict[str, Any] = {}
        required: list[str] = []
        for field_decl in _iter_field_declarations(struct_type_node):
            tag_node = next((c for c in field_decl.children if c.type == "raw_string_literal"), None)
            if tag_node is None:
                continue  # untagged fields are not part of the JSON contract
            json_name = _json_tag_name(tag_node, source)
            if json_name is None or json_name == "-":
                continue
            type_node = next(
                (c for c in field_decl.children if c.type in ("type_identifier", "qualified_type", "slice_type")),
                None,
            )
            if type_node is None:
                raise ValueError(f"Could not find a type node for field tagged {json_name!r} in {struct_name}")
            properties[json_name] = _type_node_to_schema(type_node, source, known_structs)
            required.append(json_name)
        structs[struct_name] = {
            "type": "object",
            "properties": properties,
            "required": required,
        }
    return structs


def parse_go_string_consts(source: bytes, name_prefix: str) -> dict[str, str]:
    """Extract `Name = "value"` constants whose Go identifier starts with name_prefix.

    Covers both single `const X = "v"` declarations and grouped `const ( ... )` blocks. Typed
    constants (`UnitNone Unit = ""`) are included; non-string values are ignored.
    """
    tree = Parser(_GO_LANGUAGE).parse(source)
    results: dict[str, str] = {}
    for declaration in (n for n in tree.root_node.children if n.type == "const_declaration"):
        for spec in (c for c in declaration.children if c.type == "const_spec"):
            name_node = next((c for c in spec.children if c.type == "identifier"), None)
            value_list = next((c for c in spec.children if c.type == "expression_list"), None)
            if name_node is None or value_list is None:
                continue
            literal = next((c for c in value_list.children if c.type == "interpreted_string_literal"), None)
            name = _node_text(name_node, source)
            if literal is not None and name.startswith(name_prefix):
                results[name] = _node_text(literal, source)[1:-1]
    return results


def build_schema(source_dir: Path, api_go_relpath: str, perf_go_relpath: str) -> dict[str, Any]:
    structs = parse_go_structs((source_dir / api_go_relpath).read_bytes())
    perf_source = (source_dir / perf_go_relpath).read_bytes()
    return {
        "_meta": {
            "description": (
                "Snapshot of llama-swap's /api/performance response structs (JSON Schema) and the metric "
                "and unit names it can carry, generated from "
                "the Go source via scripts/generate/schemas/generate_llama_swap_performance_schema.py. "
                "Manually maintained: re-run after upgrading the reference llama-swap "
                "checkout and diff against performance_stats.py's parser models."
            ),
            "source_repo_commit": _git_commit_hash(source_dir),
            "source_files": {"response": api_go_relpath, "metrics": perf_go_relpath},
        },
        "metric_names": sorted(parse_go_string_consts(perf_source, "Metric").values()),
        "unit_names": sorted(v for v in parse_go_string_consts(perf_source, "Unit").values() if v),
        "$defs": structs,
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a snapshot of llama-swap's /api/performance response structs and metric names."
    )
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Path to a local llama-swap git checkout (e.g. ~/3rd/llama-swap).",
    )
    parser.add_argument(
        "--api-go",
        default="internal/server/perf.go",
        help="Path to the file defining the /api/performance structs, relative to --source.",
    )
    parser.add_argument(
        "--perf-go",
        default="internal/perf/perf.go",
        help="Path to the file defining metric and unit names, relative to --source.",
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
    schema = build_schema(args.source, args.api_go, args.perf_go)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.output} (source commit {schema['_meta']['source_repo_commit']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
