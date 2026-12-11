"""Compare the hand-authored database column ledger with SQLModel metadata."""

from __future__ import annotations

from collections import Counter
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

type DatabaseColumn = tuple[str, str]


class ColumnManagementCategory(StrEnum):
    """Closed vocabulary for database column management responsibility."""

    WEB_EDITABLE = "web_editable"
    READ_ONLY = "read_only"
    CLI_ONLY = "cli_only"
    SECRET_OR_HIDDEN = "secret_or_hidden"
    SYSTEM_MANAGED = "system_managed"
    NOT_MANAGED = "not_managed"


class ColumnManagementEntry(BaseModel):
    """One hand-authored management decision for one database column."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    table: str = Field(min_length=1)
    column: str = Field(min_length=1)
    category: ColumnManagementCategory
    owner: str = Field(min_length=1)
    management_surface: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class ColumnManagementInventory(BaseModel):
    """JSON document containing the complete database column ledger."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    columns: tuple[ColumnManagementEntry, ...] = Field(min_length=1)


def load_metadata_columns() -> tuple[DatabaseColumn, ...]:
    """Load the application SQLModel metadata column set."""
    from sqlmodel import SQLModel

    from filomesa.infrastructure.database import models as database_models

    _ = database_models

    return tuple(
        (table.name, column.name)
        for table in sorted(SQLModel.metadata.tables.values(), key=lambda item: item.name)
        if not table.name.startswith("_")
        for column in table.columns
    )


def check_inventory(
    inventory: ColumnManagementInventory,
    expected_columns: tuple[DatabaseColumn, ...] | set[DatabaseColumn],
) -> list[str]:
    """Return ledger violations against an independently supplied column set."""
    entries = inventory.columns
    entry_keys = [(entry.table, entry.column) for entry in entries]
    counts = Counter(entry_keys)
    issues: list[str] = []

    for key, count in sorted(counts.items()):
        if count > 1:
            issues.append(f"duplicate inventory column '{key[0]}.{key[1]}' ({count} entries)")

    actual_columns = set(entry_keys)
    expected_column_set = set(expected_columns)
    for table, column in sorted(actual_columns - expected_column_set):
        issues.append(f"unknown inventory column '{table}.{column}'")
    for table, column in sorted(expected_column_set - actual_columns):
        issues.append(f"missing inventory column '{table}.{column}'")

    for entry in entries:
        if not entry.owner.strip():
            issues.append(f"inventory column '{entry.table}.{entry.column}' has an empty owner")
    return issues
