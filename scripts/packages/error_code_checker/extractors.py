"""Extract error codes and categories from Python and JSON files."""

import ast
import json
import sys
from pathlib import Path
from typing import Any, cast


def extract_error_codes_from_python(codes_file: Path) -> set[str]:
    """Extract all error codes from Python error code definitions."""
    tree = _parse_python_ast(codes_file)
    if not tree:
        return set()

    return set(_iter_error_code_values(tree))


def extract_error_categories_from_python(codes_file: Path) -> set[str]:
    """Extract ErrorCategory values from Python error code definitions."""
    tree = _parse_python_ast(codes_file)
    if not tree:
        return set()
    return set(_iter_error_category_values(tree))


def extract_error_keys_from_json(json_file: Path) -> set[str]:
    """Extract error keys from localization JSON file."""
    with json_file.open(encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)

    error_keys: set[str] = set()

    # For error.json files, prepend "error." to all keys since they're at the root level
    is_error_file = json_file.name == "error.json"

    def collect_keys(obj: dict[str, Any], prefix: str = "") -> None:
        for key, value in obj.items():
            current_key = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                dict_value = cast(dict[str, Any], value)
                collect_keys(dict_value, current_key)
            elif current_key.startswith("error.") or (is_error_file and not current_key.startswith("error.")):
                # For error.json, prepend "error." if not already present
                final_key = current_key if current_key.startswith("error.") else f"error.{current_key}"
                error_keys.add(final_key)

    collect_keys(data)
    return error_keys


def extract_error_category_keys_from_json(json_file: Path) -> set[str]:
    """Extract error category keys (error.auth, error.chat, etc.) from localization JSON file."""
    data = _load_json(json_file)
    if data is None:
        return set()

    if json_file.name == "error.json":
        return _extract_categories_from_root(data)
    return _extract_categories_from_section(data)


def extract_http_status_mappings(http_codes_file: Path) -> dict[str, str]:
    """Extract HTTP status code mappings from http_codes.py file."""
    mappings: dict[str, str] = {}
    tree = _parse_python_ast(http_codes_file, required=False)
    if not tree:
        return mappings

    http_status_map = _find_http_status_map(tree)
    if not http_status_map:
        return mappings

    for key_node in http_status_map.keys:
        if key_node is None:
            continue
        error_code = _extract_constant_string(key_node)
        if error_code:
            mappings[error_code] = "mapped"

    return mappings


def remove_unused_keys_from_json(json_file: Path, unused_keys: set[str]) -> None:
    """Remove unused error keys from localization JSON file."""
    data = _load_json(json_file)
    if data is None:
        return

    if _remove_keys(data, unused_keys):
        with json_file.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"  Removed {len(unused_keys)} unused error codes from {json_file.name}")
    else:
        print(f"  No unused error codes to remove from {json_file.name}")


def _parse_python_ast(path: Path, required: bool = True) -> ast.AST | None:
    if not path.exists():
        if required:
            print(f"Error: {path} not found")
            sys.exit(1)
        print(f"Error: {path} not found")
        return None
    try:
        with path.open(encoding="utf-8") as file_handle:
            return ast.parse(file_handle.read())
    except Exception as exc:  # noqa: BLE001 - we need to report any parsing error
        print(f"Warning: Could not parse {path}: {exc}", file=sys.stderr)
        return None


def _iter_error_code_values(tree: ast.AST) -> list[str]:
    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name.endswith("ErrorCode"):
            for target, value_node, _ in _iter_assignments(node):
                value = _extract_constant_string(value_node)
                if isinstance(target, ast.Name) and value and value.startswith("error."):
                    values.append(value)
    return values


def _iter_error_category_values(tree: ast.AST) -> list[str]:
    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "ErrorCategory":
            for target, value_node, _ in _iter_assignments(node):
                category = _extract_constant_string(value_node)
                if isinstance(target, ast.Name) and category:
                    values.append(category)
    return values


def _iter_assignments(node: ast.ClassDef) -> list[tuple[ast.expr, ast.expr, int]]:
    assignments: list[tuple[ast.expr, ast.expr, int]] = []
    for child in node.body:
        if isinstance(child, ast.Assign):
            for target in child.targets:
                assignments.append((target, child.value, child.lineno))
    return assignments


def _extract_constant_string(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _find_http_status_map(tree: ast.AST) -> ast.Dict | None:
    for node in ast.walk(tree):
        value_node = None
        if isinstance(node, ast.Assign):
            value_node = _get_value_if_target_matches(node.targets, node.value)
        elif isinstance(node, ast.AnnAssign):
            value_node = _get_value_if_target_matches([node.target], node.value)
        if isinstance(value_node, ast.Dict):
            return value_node
    return None


def _get_value_if_target_matches(targets: list[ast.expr], value_node: ast.expr | None) -> ast.expr | None:
    for target in targets:
        if isinstance(target, ast.Name) and target.id == "HTTP_STATUS_MAP":
            return value_node
    return None


def _load_json(json_file: Path) -> dict[str, Any] | None:
    try:
        with json_file.open(encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:  # noqa: BLE001 - JSON errors should be reported
        print(f"Warning: Could not read {json_file}: {exc}", file=sys.stderr)
        return None


def _remove_keys(obj: dict[str, Any], unused_keys: set[str], prefix: str = "") -> bool:
    keys_to_remove: list[str] = []
    modified = False

    for key, value in obj.items():
        current_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            dict_value = cast(dict[str, Any], value)
            if _remove_keys(dict_value, unused_keys, current_key):
                modified = True
            if not value:
                keys_to_remove.append(key)
        elif current_key in unused_keys:
            keys_to_remove.append(key)
            modified = True

    for key in keys_to_remove:
        del obj[key]

    return modified or bool(keys_to_remove)


def _extract_categories_from_root(data: dict[str, Any]) -> set[str]:
    category_keys: set[str] = set()
    for category_key, category_value in data.items():
        if isinstance(category_value, dict):
            category_keys.add(f"error.{category_key}")
    return category_keys


def _extract_categories_from_section(data: dict[str, Any]) -> set[str]:
    category_keys: set[str] = set()
    error_section = data.get("error")
    if isinstance(error_section, dict):
        typed_section = cast(dict[str, Any], error_section)
        for category_key, category_value in typed_section.items():
            if isinstance(category_value, dict):
                category_keys.add(f"error.{category_key}")
    return category_keys
