#!/usr/bin/env python3
"""Check for duplicate schema names in OpenAPI spec."""

import io
import json
import os
import sys
from collections import Counter
from pathlib import Path


def check_duplicates(schemas: dict[str, object]) -> bool:
    """Check for duplicate schema names.

    Returns True if duplicates found.
    """
    schema_names = list(schemas.keys())
    name_counts = Counter(schema_names)
    duplicates = {name: count for name, count in name_counts.items() if count > 1}

    if duplicates:
        print("❌ Duplicate schema names found in OpenAPI spec:")
        for name, count in duplicates.items():
            print(f"   - {name} (appears {count} times)")
        print("\nThis causes non-deterministic code generation.")
        print("Please rename schemas to be unique (e.g., UserResponse → AdminUserResponse)")
        return True
    return False


def extract_base_name(name: str) -> str:
    """Extract base name by removing common suffixes."""
    for suffix in ["-Input", "-Output", "Request", "Response"]:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def get_suffix_pattern(names: list[str]) -> set[str]:
    """Extract suffix patterns from schema names."""
    suffixes: set[str] = set()
    for name in names:
        if name.endswith("-Input"):
            suffixes.add("-Input")
        elif name.endswith("-Output"):
            suffixes.add("-Output")
        elif name.endswith("Request"):
            suffixes.add("Request")
        elif name.endswith("Response"):
            suffixes.add("Response")
        else:
            suffixes.add("base")  # No standard suffix
    return suffixes


def is_standard_pattern(suffixes: set[str]) -> bool:
    """Check if suffixes follow standard Request/Response or Input/Output pattern."""
    # Standard pairs
    if suffixes == {"Request", "Response"} or suffixes == {"-Input", "-Output"}:
        return True
    # A model used by an endpoint-less contract may also coexist with FastAPI's
    # validation and serialization variants.
    if suffixes == {"base", "-Input", "-Output"}:
        return True
    # Base + Response (e.g., Settings + SettingsResponse)
    if suffixes == {"base", "Response"}:
        return True
    # Base + Request (e.g., Login + LoginRequest)
    if suffixes == {"base", "Request"}:
        return True
    return False


def check_similar_names(schemas: dict[str, object]) -> None:
    """Check for similar schema names that might cause confusion."""
    schema_names = list(schemas.keys())
    base_names: dict[str, list[str]] = {}

    for name in schema_names:
        base = extract_base_name(name)
        if base in base_names:
            base_names[base].append(name)
        else:
            base_names[base] = [name]

    warnings: dict[str, list[str]] = {}
    for base, names in base_names.items():
        if len(names) > 1 and not is_standard_pattern(get_suffix_pattern(names)):
            warnings[base] = names

    if warnings:
        print("⚠️  Similar schema names detected (may cause confusion):")
        for base, names in warnings.items():
            print(f"   - Base: {base}")
            for name in names:
                print(f"     • {name}")
        print()


def run_check(schema_file: Path) -> int:
    with schema_file.open() as f:
        schema = json.load(f)

    # Get schemas
    schemas: dict[str, object] = schema.get("components", {}).get("schemas", {})
    schema_count = len(schemas)

    # Check for duplicates
    if check_duplicates(schemas):
        return 1

    # Check for similar names (warning only)
    check_similar_names(schemas)

    print(f"✅ No duplicate schema names ({schema_count} schemas checked)")
    return 0


def main() -> int:
    # Ensure stdout is in blocking mode to prevent BlockingIOError when piping
    try:
        os.set_blocking(sys.stdout.fileno(), True)
    except AttributeError, io.UnsupportedOperation:
        # stdout doesn't support fileno() (e.g., in tests with StringIO)
        pass

    if len(sys.argv) != 2:
        print("Usage: check-openapi-duplicates.py <openapi.json>")
        return 1

    schema_file = Path(sys.argv[1])

    if not schema_file.exists():
        print(f"❌ Schema file not found: {schema_file}")
        return 1

    return run_check(schema_file)


if __name__ == "__main__":
    sys.exit(main())
