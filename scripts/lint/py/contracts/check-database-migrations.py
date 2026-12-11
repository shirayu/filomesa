#!/usr/bin/env python3
"""Check the database migration graph and revision source boundary."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.database_migration_checker.checker import check_database_migration_contract


def run_check(root: Path) -> list[str]:
    """Return database migration contract issues."""
    return check_database_migration_contract(root)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    issues = run_check(args.root)
    for issue in issues:
        rich_console.print_error(issue)
    if not issues:
        rich_console.print_success("Database migration contract OK")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
