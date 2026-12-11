"""Guards for redundant SQLModel index declarations."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import Index
from sqlmodel import SQLModel

import filomesa.infrastructure.database.models as _models

_ = _models


def _index_columns(index: Index) -> tuple[str, ...]:
    return tuple(column.name for column in index.columns)


def test_model_indexes_do_not_duplicate_same_column_set() -> None:
    """No table should declare two indexes with the same columns and uniqueness."""
    duplicates: list[str] = []

    for table in SQLModel.metadata.tables.values():
        by_signature: dict[tuple[tuple[str, ...], bool], list[str]] = defaultdict(list)
        for index in table.indexes:
            by_signature[(_index_columns(index), bool(index.unique))].append(index.name or "<unnamed>")

        for (columns, unique), names in by_signature.items():
            if len(names) > 1:
                unique_label = "unique " if unique else ""
                duplicates.append(f"{table.name}: {unique_label}{columns} -> {', '.join(sorted(names))}")

    assert duplicates == []


def test_model_indexes_do_not_duplicate_primary_key_prefixes() -> None:
    """Avoid explicit indexes already covered by the table primary key prefix."""
    redundant: list[str] = []

    for table in SQLModel.metadata.tables.values():
        primary_key_columns = tuple(column.name for column in table.primary_key.columns)
        if not primary_key_columns:
            continue

        for index in table.indexes:
            columns = _index_columns(index)
            if columns == primary_key_columns[: len(columns)]:
                redundant.append(f"{table.name}: {index.name or '<unnamed>'} duplicates primary key prefix {columns}")

    assert redundant == []


# PostgreSQL truncates (and errors on lookup ambiguity for) identifiers beyond this length.
_POSTGRESQL_IDENTIFIER_MAX_LENGTH = 63


def test_named_indexes_and_constraints_fit_postgresql_identifier_limit() -> None:
    """A column rename that adds a few characters can silently push an index/constraint
    name past PostgreSQL's 63-byte identifier limit (this happened when chat_id became
    session_id on workflow_executions). Catch that before it reaches a running database."""
    too_long: list[str] = []

    for table in SQLModel.metadata.tables.values():
        named_objects = [*table.indexes, *table.constraints]
        for named_object in named_objects:
            name = named_object.name
            if isinstance(name, str) and len(name) > _POSTGRESQL_IDENTIFIER_MAX_LENGTH:
                too_long.append(f"{table.name}: {name} ({len(name)} chars)")

    assert too_long == []
