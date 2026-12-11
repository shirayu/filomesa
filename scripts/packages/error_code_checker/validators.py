"""Validate error code consistency and synchronization."""

import ast
import sys
from pathlib import Path

from scripts.packages.error_code_checker.extractors import (
    extract_error_categories_from_python,
    extract_error_category_keys_from_json,
    extract_error_codes_from_python,
    extract_error_keys_from_json,
    extract_http_status_mappings,
    remove_unused_keys_from_json,
)
from scripts.packages.error_code_checker.models import ErrorCodePrefixViolation, ErrorCodeValue


def check_error_code_prefix_consistency(codes_file: Path) -> list[ErrorCodePrefixViolation]:
    """Check CategorizedErrorCode subclasses for prefix consistency with _category attribute."""
    violations: list[ErrorCodePrefixViolation] = []

    if not codes_file.exists():
        print(f"Error: {codes_file} not found")
        return violations

    tree = _parse_codes_file(codes_file)
    if not tree:
        return violations

    error_category_map = _extract_error_category_map(tree)
    for class_node in _iter_categorized_error_classes(tree):
        category_value = _extract_category_value(class_node, error_category_map)
        if not isinstance(category_value, str):
            continue

        expected_prefix = f"error.{category_value}."
        inconsistent_values = _find_inconsistent_prefixes(class_node, expected_prefix)
        if inconsistent_values:
            violations.append(
                ErrorCodePrefixViolation(
                    class_name=class_node.name,
                    expected_prefix=expected_prefix,
                    category_value=category_value,
                    inconsistent_values=inconsistent_values,
                )
            )

    return violations


def check_http_status_mapping_sync(codes_file: Path, http_codes_file: Path) -> bool:
    """Check if all error codes have HTTP status mappings defined."""
    print("\nChecking HTTP status code mapping synchronization...")

    # Extract error codes from Python
    python_codes = extract_error_codes_from_python(codes_file)
    print(f"Found {len(python_codes)} error codes in Python")

    # Extract HTTP status mappings
    http_mappings = extract_http_status_mappings(http_codes_file)
    print(f"Found {len(http_mappings)} HTTP status mappings")

    # Check for missing mappings
    missing_mappings = python_codes - set(http_mappings.keys())
    if missing_mappings:
        print("❌ Error: Missing HTTP status mappings for error codes:")
        for code in sorted(missing_mappings):
            print(f"  - {code}")
        return True

    # Check for unused mappings
    unused_mappings = set(http_mappings.keys()) - python_codes
    if unused_mappings:
        print("⚠️  Warning: Unused HTTP status mappings:")
        for code in sorted(unused_mappings):
            print(f"  - {code}")
        print("💡 These mappings may need to be removed from HTTP_STATUS_MAP")

    print("✅ HTTP status code mapping synchronization check passed.")
    return False


def check_error_category_sync(codes_file: Path, locales_dir: Path) -> bool:
    """Check if ErrorCategory values match error category keys in localization files."""
    print("\nChecking ErrorCategory synchronization...")

    # Extract ErrorCategory values from Python
    python_categories = extract_error_categories_from_python(codes_file)
    print(f"Found {len(python_categories)} error categories in Python")

    # Convert to expected error category keys format (error.xxx)
    expected_category_keys = {f"error.{cat}" for cat in python_categories}

    # Only check error.json files
    json_files = [f for f in locales_dir.glob("**/*.json") if f.name == "error.json"]
    category_errors_found = False

    # Check each localization file
    for json_file in json_files:
        print(f"\nChecking error categories in {json_file.name}...")
        json_category_keys = extract_error_category_keys_from_json(json_file)
        print(f"Found {len(json_category_keys)} error category keys in {json_file.name}")

        # Check for missing category keys in JSON
        missing_categories = expected_category_keys - json_category_keys
        if missing_categories:
            print(f"❌ Error: Missing error category keys in {json_file.name}:")
            for category in sorted(missing_categories):
                print(f"  - {category}")
            category_errors_found = True

        # Check for unexpected category keys in JSON
        unexpected_categories = json_category_keys - expected_category_keys
        if unexpected_categories:
            print(f"⚠️  Warning: Unexpected error category keys in {json_file.name}:")
            for category in sorted(unexpected_categories):
                print(f"  - {category}")
            print("💡 These categories may need to be added to ErrorCategory enum or removed from JSON")

    return category_errors_found


def check_localization_sync(python_codes: set[str], json_files: list[Path], remove_unused: bool) -> bool:
    """Check synchronization between Python error codes and localization files."""
    errors_found = False

    # Check each localization file (only error.json files)
    for json_file in json_files:
        errors_found = _check_single_localization_file(json_file, python_codes, remove_unused) or errors_found

    return errors_found


def _check_single_localization_file(json_file: Path, python_codes: set[str], remove_unused: bool) -> bool:
    print(f"\nChecking {json_file.name}...")
    json_keys = extract_error_keys_from_json(json_file)
    print(f"Found {len(json_keys)} error keys in {json_file.name}")

    missing_in_json = python_codes - json_keys
    unused_in_json = json_keys - python_codes
    errors_found = _report_missing_codes(json_file, missing_in_json)

    if unused_in_json:
        _handle_unused_codes(json_file, unused_in_json, remove_unused)

    return errors_found


def _report_missing_codes(json_file: Path, missing_in_json: set[str]) -> bool:
    if not missing_in_json:
        return False
    print(f"❌ Error: Missing error codes in {json_file.name}:")
    for code in sorted(missing_in_json):
        print(f"  - {code}")
    return True


def _handle_unused_codes(json_file: Path, unused_in_json: set[str], remove_unused: bool) -> None:
    if remove_unused:
        print(f"🗑️  Removing unused error codes from {json_file.name}:")
        for code in sorted(unused_in_json):
            print(f"  - {code}")
        remove_unused_keys_from_json(json_file, unused_in_json)
        return
    print(f"⚠️  Warning: Unused error codes in {json_file.name}:")
    for code in sorted(unused_in_json):
        print(f"  - {code}")
    print("💡 Hint: Use --remove-unused to automatically remove these unused error codes")


def _parse_codes_file(codes_file: Path) -> ast.AST | None:
    try:
        with open(codes_file, encoding="utf-8") as f:
            content = f.read()
        return ast.parse(content)
    except Exception as exc:
        print(f"Warning: Could not parse {codes_file}: {exc}", file=sys.stderr)
        return None


def _extract_error_category_map(tree: ast.AST) -> dict[str, str]:
    error_category_map: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "ErrorCategory":
            for target, value_node in _iter_constant_assignments(node):
                if isinstance(target, ast.Name) and isinstance(value_node.value, str):
                    error_category_map[target.id] = value_node.value
    return error_category_map


def _iter_categorized_error_classes(tree: ast.AST) -> list[ast.ClassDef]:
    categorized: list[ast.ClassDef] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if node.name == "CategorizedErrorCode":
            continue
        if any(isinstance(base, ast.Name) and base.id == "CategorizedErrorCode" for base in node.bases):
            categorized.append(node)
    return categorized


def _extract_category_value(class_node: ast.ClassDef, error_category_map: dict[str, str]) -> str | None:
    for target, value_node in _iter_constant_assignments(class_node):
        if isinstance(target, ast.Name) and target.id == "_category":
            if isinstance(value_node.value, str):
                return value_node.value
    for target, value_node in _iter_attribute_assignments(class_node):
        if isinstance(target, ast.Name) and target.id == "_category":
            if isinstance(value_node.value, ast.Name) and value_node.value.id == "ErrorCategory":
                return error_category_map.get(value_node.attr)
    return None


def _find_inconsistent_prefixes(class_node: ast.ClassDef, expected_prefix: str) -> list[ErrorCodeValue]:
    error_code_values = [
        ErrorCodeValue(name=target.id, value=str(value_node.value), line=lineno)
        for target, value_node, lineno in _iter_string_assignments(class_node)
        if target.id != "_category"
    ]
    return [item for item in error_code_values if not item.value.startswith(expected_prefix)]


def _iter_constant_assignments(class_node: ast.ClassDef) -> list[tuple[ast.expr, ast.Constant]]:
    assignments: list[tuple[ast.expr, ast.Constant]] = []
    for class_item in class_node.body:
        if isinstance(class_item, ast.Assign):
            for target in class_item.targets:
                if isinstance(class_item.value, ast.Constant) and isinstance(class_item.value.value, str):
                    assignments.append((target, class_item.value))
    return assignments


def _iter_attribute_assignments(class_node: ast.ClassDef) -> list[tuple[ast.expr, ast.Attribute]]:
    assignments: list[tuple[ast.expr, ast.Attribute]] = []
    for class_item in class_node.body:
        if isinstance(class_item, ast.Assign) and isinstance(class_item.value, ast.Attribute):
            for target in class_item.targets:
                assignments.append((target, class_item.value))
    return assignments


def _iter_string_assignments(class_node: ast.ClassDef) -> list[tuple[ast.Name, ast.Constant, int]]:
    assignments: list[tuple[ast.Name, ast.Constant, int]] = []
    for class_item in class_node.body:
        if not isinstance(class_item, ast.Assign):
            continue
        if not isinstance(class_item.value, ast.Constant):
            continue
        if not isinstance(class_item.value.value, str):
            continue
        for target in class_item.targets:
            if isinstance(target, ast.Name):
                assignments.append((target, class_item.value, class_item.lineno))
    return assignments
