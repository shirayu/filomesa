"""Check the operator configuration access inventory."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.configuration_management.checker import run_check as _run_check


def run_check(project_root: Path = Path(".")) -> list[str]:
    """Return management access inventory violations for a repository root."""
    return _run_check(project_root)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check configuration management access coverage.")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    args = parser.parse_args()
    issues = run_check(args.project_root.resolve())
    for issue in issues:
        rich_console.print_plain(issue)
    if issues:
        return 1
    rich_console.print_success("Configuration management contract is valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
