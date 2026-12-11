#!/usr/bin/env python3
"""Check if the export schema file matches the generated schema output."""

import io
import json
import os
import sys
from pathlib import Path


def generate_schema() -> str:
    """Generate the schema by directly calling the Pydantic model.

    Returns:
        The generated schema as a JSON string.
    """
    try:
        from filomesa.presentation.schemas.export import ChatPortableDocument

        # Generate schema from Pydantic model
        schema = ChatPortableDocument.model_json_schema()

        # Format as JSON string with consistent formatting
        return json.dumps(schema, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error generating schema: {e}")
        sys.exit(1)


def compare_schemas(expected_path: Path, generated_content: str) -> bool:
    """Compare the expected schema file with the generated content.

    Args:
        expected_path: Path to the expected schema file
        generated_content: The generated schema content as a string

    Returns:
        True if schemas match, False otherwise
    """
    if not expected_path.exists():
        print(f"Error: Expected schema file not found: {expected_path}")
        print("Run 'task build:generate:schema:session' to create the base schema file.")
        return False

    # Read expected schema
    expected_content = expected_path.read_text()

    # Parse both as JSON to normalize formatting differences
    try:
        expected_json = json.loads(expected_content)
        generated_json = json.loads(generated_content)
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON: {e}")
        return False

    # Compare the parsed JSON objects
    if expected_json != generated_json:
        print("Schema mismatch detected!")
        print()
        print("The generated export schema does not match the committed version.")
        print()
        print("This indicates that the internal code has changed in a way that affects")
        print("the export format. This is a breaking change that requires:")
        print()
        print("1. Review the schema changes carefully")
        print("2. Update the format version in ExportInfo if needed")
        print("3. Update the schema file: task build:generate:schema:session")
        print("4. Commit the updated schema file")
        print()
        print("Differences:")

        # Try to show a more detailed diff
        try:
            import difflib

            expected_lines = json.dumps(expected_json, indent=2, sort_keys=True).splitlines(keepends=True)
            generated_lines = json.dumps(generated_json, indent=2, sort_keys=True).splitlines(keepends=True)
            diff = difflib.unified_diff(
                expected_lines,
                generated_lines,
                fromfile=str(expected_path),
                tofile="generated",
                lineterm="",
            )
            print("".join(diff))
        except Exception:
            print("(Unable to show detailed diff)")

        return False

    return True


def run_check(schema_file: Path) -> bool:
    print("Checking export schema synchronization...")
    print(f"Schema file: {schema_file}")
    print()

    # Generate the current schema
    print("Generating schema from current code...")
    generated_schema = generate_schema()

    # Compare with expected schema
    print("Comparing with committed schema...")
    return compare_schemas(schema_file, generated_schema)


def main() -> None:
    """Main function to check export schema synchronization."""
    import argparse

    parser = argparse.ArgumentParser(description="Check that export schema file matches generated output")
    parser.add_argument(
        "--schema-file",
        type=Path,
        required=True,
        help="Path to the schema file to check",
    )
    args = parser.parse_args()

    # Ensure stdout is in blocking mode to prevent BlockingIOError when piping
    try:
        os.set_blocking(sys.stdout.fileno(), True)
    except AttributeError, io.UnsupportedOperation:
        # stdout doesn't support fileno() (e.g., in tests with StringIO)
        pass

    if run_check(args.schema_file):
        print()
        print("Schema synchronization check passed!")
        sys.exit(0)

    print()
    print("Schema synchronization check failed!")
    sys.exit(1)


if __name__ == "__main__":
    main()
