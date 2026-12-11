"""Tests for the database column management contract checker."""

import pytest
from pydantic import ValidationError

from scripts.packages.database_column_management.checker import (
    ColumnManagementCategory,
    ColumnManagementEntry,
    ColumnManagementInventory,
    check_inventory,
)


def _entry(
    table: str, column: str, *, category: ColumnManagementCategory | str = ColumnManagementCategory.SYSTEM_MANAGED
) -> dict[str, str]:
    return {
        "table": table,
        "column": column,
        "category": category.value if isinstance(category, ColumnManagementCategory) else category,
        "owner": "test-owner",
        "management_surface": "test-surface",
        "rationale": "test rationale",
    }


def _inventory(*entries: dict[str, str]) -> ColumnManagementInventory:
    return ColumnManagementInventory.model_validate({"columns": list(entries)})


def test_check_inventory_accepts_closed_complete_ledger() -> None:
    inventory = _inventory(
        _entry("users", "id"), _entry("users", "expires_at", category=ColumnManagementCategory.WEB_EDITABLE)
    )

    assert check_inventory(inventory, {("users", "id"), ("users", "expires_at")}) == []


@pytest.mark.parametrize(
    ("entries", "expected", "message"),
    [
        (
            [_entry("users", "id")],
            {("users", "id"), ("users", "expires_at")},
            "missing inventory column 'users.expires_at'",
        ),
        (
            [_entry("users", "id"), _entry("users", "unknown")],
            {("users", "id")},
            "unknown inventory column 'users.unknown'",
        ),
        (
            [_entry("users", "id"), _entry("users", "id")],
            {("users", "id")},
            "duplicate inventory column 'users.id' (2 entries)",
        ),
    ],
)
def test_check_inventory_reports_column_set_violations(
    entries: list[dict[str, str]], expected: set[tuple[str, str]], message: str
) -> None:
    assert message in check_inventory(_inventory(*entries), expected)


def test_inventory_rejects_invalid_category() -> None:
    with pytest.raises(ValidationError, match="category"):
        _inventory(_entry("users", "id", category="not-a-category"))


def test_inventory_rejects_missing_owner() -> None:
    entry = _entry("users", "id")
    entry["owner"] = ""

    with pytest.raises(ValidationError, match="owner"):
        _inventory(entry)


def test_entry_requires_management_surface_and_rationale() -> None:
    entry = _entry("users", "id")
    entry.pop("management_surface")
    entry.pop("rationale")

    with pytest.raises(ValidationError, match="management_surface|rationale"):
        ColumnManagementEntry.model_validate(entry)
