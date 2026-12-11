#!/usr/bin/env python3
"""Check synchronization between error codes and localization files."""

import io
import os
import sys
from pathlib import Path

from scripts.packages.error_code_checker.extractors import (
    extract_error_categories_from_python,
    extract_error_category_keys_from_json,
    extract_error_codes_from_python,
    extract_error_keys_from_json,
    extract_http_status_mappings,
)
from scripts.packages.error_code_checker.validators import (
    check_error_category_sync,
    check_error_code_prefix_consistency,
    check_http_status_mapping_sync,
    check_localization_sync,
)

__all__ = [
    "check_error_category_sync",
    "check_error_code_prefix_consistency",
    "check_http_status_mapping_sync",
    "extract_error_categories_from_python",
    "extract_error_category_keys_from_json",
    "extract_error_codes_from_python",
    "extract_error_keys_from_json",
    "extract_http_status_mappings",
]


# Helper utilities
def _load_localization_files(locales_dir: Path) -> tuple[Path, list[Path], list[str]]:
    issues: list[str] = []
    if not locales_dir.exists():
        issues.append(f"Error: {locales_dir} not found")
        return locales_dir, [], issues
    json_files = list(locales_dir.glob("**/*.json"))
    if not json_files:
        issues.append(f"Error: No JSON files found in {locales_dir}")
    return locales_dir, json_files, issues


def _report_prefix_violations(codes_file: Path) -> bool:
    print("\nChecking CategorizedErrorCode prefix consistency...")
    prefix_violations = check_error_code_prefix_consistency(codes_file)
    if not prefix_violations:
        print("✅ CategorizedErrorCode prefix consistency check passed.")
        return False

    print("❌ CategorizedErrorCode prefix inconsistencies found:")
    for violation in prefix_violations:
        print(f"  Class {violation.class_name}:")
        print(f"    Category: {violation.category_value}")
        print(f"    Expected prefix: {violation.expected_prefix}")
        print("    Inconsistent values:")
        for item in violation.inconsistent_values:
            print(f'      Line {item.line}: {item.name} = "{item.value}"')
        print()
    return True


def _filter_error_json_files(json_files: list[Path], locales_dir: Path) -> tuple[list[Path], list[str]]:
    error_json_files = [f for f in json_files if f.name == "error.json"]
    if not error_json_files:
        return [], [f"Error: No error.json files found in {locales_dir}"]
    return error_json_files, []


def run_check(
    codes_file: Path,
    locales_dir: Path,
    http_codes_file: Path,
    *,
    remove_unused: bool = False,
) -> bool:
    """Run error code synchronization checks and return whether any errors were found."""
    python_codes = extract_error_codes_from_python(codes_file)
    print(f"Found {len(python_codes)} error codes in Python")

    resolved_locales_dir, json_files, localization_file_issues = _load_localization_files(locales_dir)
    for issue in localization_file_issues:
        print(issue)
    if localization_file_issues:
        return True

    errors_found = _report_prefix_violations(codes_file)
    error_json_files, error_json_issues = _filter_error_json_files(json_files, resolved_locales_dir)
    for issue in error_json_issues:
        print(issue)
    if error_json_issues:
        return True

    localization_errors = check_localization_sync(python_codes, error_json_files, remove_unused)
    category_errors = check_error_category_sync(codes_file, resolved_locales_dir)
    http_mapping_errors = check_http_status_mapping_sync(codes_file, http_codes_file)
    return errors_found or localization_errors or category_errors or http_mapping_errors


def main() -> None:
    """Main function to check error code synchronization."""
    import argparse

    parser = argparse.ArgumentParser(description="Check error code synchronization")
    parser.add_argument(
        "--codes-file", default="filomesa/domain/errors/codes.py", help="Path to Python error codes file"
    )
    parser.add_argument("--locales-dir", default="frontend/src/locales", help="Path to locales directory")
    parser.add_argument(
        "--http-codes-file", default="filomesa/infrastructure/error_handlers.py", help="Path to HTTP status codes file"
    )
    parser.add_argument(
        "--remove-unused", action="store_true", help="Remove unused error codes from localization files"
    )
    args = parser.parse_args()

    # Ensure stdout is in blocking mode to prevent BlockingIOError when piping
    try:
        os.set_blocking(sys.stdout.fileno(), True)
    except AttributeError, io.UnsupportedOperation:
        # stdout doesn't support fileno() (e.g., in tests with StringIO)
        pass

    print("Checking error code synchronization...")

    errors_found = run_check(
        Path(args.codes_file),
        Path(args.locales_dir),
        Path(args.http_codes_file),
        remove_unused=args.remove_unused,
    )

    if errors_found:
        print("\n❌ Error code synchronization check failed!")
        print("Please fix prefix inconsistencies, add missing error codes/categories to localization files,")
        print("and ensure all error codes have HTTP status mappings defined.")
        sys.exit(1)
    else:
        print("\n✅ Error code synchronization check passed!")


if __name__ == "__main__":
    main()
