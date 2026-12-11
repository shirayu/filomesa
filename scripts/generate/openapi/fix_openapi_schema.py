#!/usr/bin/env python3
"""Fix OpenAPI schema to replace $defs with components/schemas."""

import json
import sys
from pathlib import Path
from typing import Any, cast


def replace_refs(obj: Any, available_schemas: set[str]) -> None:
    """Recursively replace $defs references with components/schemas and fix missing suffixes."""
    if isinstance(obj, dict):
        _process_ref_dict(cast(dict[str, Any], obj), available_schemas)
    elif isinstance(obj, list):
        for item in cast(list[Any], obj):
            replace_refs(item, available_schemas)


def _process_ref_dict(obj: dict[str, Any], available_schemas: set[str]) -> None:
    for key, value in obj.items():
        if key == "$ref" and isinstance(value, str):
            obj[key] = _resolve_ref(value, available_schemas)
            continue
        replace_refs(value, available_schemas)


def _resolve_ref(value: str, available_schemas: set[str]) -> str:
    updated = value.replace("#/$defs/", "#/components/schemas/")
    schema_name = updated.split("/")[-1]
    if schema_name in available_schemas:
        return updated

    for candidate in (f"{schema_name}-Input", f"{schema_name}-Output"):
        if candidate in available_schemas:
            return updated.replace(schema_name, candidate)
    return updated


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: fix-openapi-schema.py <input_file> <output_file>")
        return 1

    input_file = Path(sys.argv[1])
    output_file = Path(sys.argv[2])

    # Load schema
    with input_file.open() as f:
        schema = json.load(f)

    # Get available schema names
    available_schemas: set[str] = set()
    if "components" in schema and "schemas" in schema["components"]:
        available_schemas = set(schema["components"]["schemas"].keys())

    # Replace $defs references and fix missing suffixes
    replace_refs(schema, available_schemas)

    # Save fixed schema
    with output_file.open("w") as f:
        json.dump(schema, f, indent=2)
        f.write("\n")

    print(f"✅ Fixed schema written to {output_file}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
