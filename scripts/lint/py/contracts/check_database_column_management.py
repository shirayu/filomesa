"""Check the hand-authored database column management ledger."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from filomesa.infrastructure.console import rich_console
from scripts.packages.database_column_management.checker import (
    ColumnManagementInventory,
    check_inventory,
    load_metadata_columns,
)

DEFAULT_INVENTORY_PATH = Path("config/database/column-ownership.json")


def _load_inventory(path: Path) -> tuple[ColumnManagementInventory | None, list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, [f"{path}: file not found"]
    except json.JSONDecodeError as exc:
        return None, [f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"]
    except OSError as exc:
        return None, [f"{path}: cannot read file: {exc}"]

    try:
        return ColumnManagementInventory.model_validate(payload), []
    except ValidationError as exc:
        return None, [f"{path}: invalid inventory contract: {error}" for error in exc.errors(include_url=False)]


def run_check(project_root: Path = Path(".")) -> list[str]:
    """Return database column ledger violations for a repository root."""
    inventory_path = project_root / DEFAULT_INVENTORY_PATH
    inventory, issues = _load_inventory(inventory_path)
    if inventory is None:
        return issues
    return check_inventory(inventory, load_metadata_columns())


def main() -> int:
    parser = argparse.ArgumentParser(description="Check database column management coverage.")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    args = parser.parse_args()
    issues = run_check(args.project_root.resolve())
    for issue in issues:
        rich_console.print_plain(issue)
    if issues:
        return 1
    rich_console.print_success("Database column management contract is valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
