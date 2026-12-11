"""Generate lint guide metadata artifacts."""

import argparse
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.lint_guides.collect import ARTIFACT_PATH, SCHEMA_PATH, generate_artifacts


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate lint guide metadata artifacts.")
    parser.add_argument("--artifact-path", type=Path, default=ARTIFACT_PATH)
    parser.add_argument("--schema-path", type=Path, default=SCHEMA_PATH)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        artifact, schema = generate_artifacts(args.artifact_path, args.schema_path, args.root.resolve())
    except (OSError, ValueError, TypeError) as error:
        rich_console.print_error(str(error))
        return 1
    rich_console.print_plain(f"Generated {artifact}")
    rich_console.print_plain(f"Generated {schema}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
