"""Unit tests for schema_verification.py."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from filomesa.infrastructure.database.schema_verification import (
    SchemaDrift,
    _check_columns,
    _check_indexes,
    _check_one_column,
    _is_autoindex,
    _pg_type_matches,
    verify_schema,
)


class _StrMock:
    """Minimal mock whose str() returns a fixed value — avoids untyped lambda."""

    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return self._value


# ---------------------------------------------------------------------------
# SchemaDrift
# ---------------------------------------------------------------------------


def test_schema_drift_empty_has_no_drift() -> None:
    assert not SchemaDrift().has_drift


@pytest.mark.parametrize(
    "field",
    [
        "missing_tables",
        "extra_tables",
        "missing_columns",
        "extra_columns",
        "column_type_mismatches",
        "column_nullable_mismatches",
        "missing_indexes",
        "extra_indexes",
    ],
)
def test_schema_drift_has_drift_for_each_field(field: str) -> None:
    drift = SchemaDrift(**{field: ["x"]})
    assert drift.has_drift


def test_schema_drift_log_all(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    drift = SchemaDrift(
        missing_tables=["mt"],
        extra_tables=["et"],
        missing_columns=["mc"],
        extra_columns=["ec"],
        column_type_mismatches=["ctm"],
        column_nullable_mismatches=["cnm"],
        missing_indexes=["mi"],
        extra_indexes=["ei"],
    )
    with caplog.at_level(logging.ERROR, logger="filomesa.infrastructure.database.schema_verification"):
        drift.log_all()

    messages = caplog.messages
    assert any("missing table" in m and "mt" in m for m in messages)
    assert any("unexpected table" in m and "et" in m for m in messages)
    assert any("missing column" in m and "mc" in m for m in messages)
    assert any("unexpected column" in m and "ec" in m for m in messages)
    assert any("column type mismatch" in m and "ctm" in m for m in messages)
    assert any("column nullable mismatch" in m and "cnm" in m for m in messages)
    assert any("missing index" in m and "mi" in m for m in messages)
    assert any("unexpected index" in m and "ei" in m for m in messages)


def test_schema_drift_remediation_message_distinguishes_missing_and_unexpected_objects() -> None:
    missing = SchemaDrift(missing_tables=["missing_table"])
    unexpected = SchemaDrift(extra_tables=["unexpected_table"])

    assert missing.remediation_message() == (
        "Missing or incompatible schema objects indicate the database was not initialized with the current "
        "provisioning path; recreate or initialize the database with `task db:setup:database` for disposable volumes, "
        "or restore the current schema with the provisioning owner."
    )
    assert unexpected.remediation_message() == (
        "Unexpected schema objects indicate a database/code version mismatch; verify the database URL and branch."
    )


# ---------------------------------------------------------------------------
# _pg_type_matches
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sa_type, pg_type",
    [
        ("AutoString", "varchar(50)"),
        ("AutoString", "character varying"),
        ("AutoString", "text"),
        ("VARCHAR", "varchar"),
        ("TEXT", "text"),
        ("INTEGER", "integer"),
        ("INTEGER", "int4"),
        ("BIGINT", "bigint"),
        ("BOOLEAN", "boolean"),
        ("UUID", "uuid"),
        ("DATETIME", "timestamp with time zone"),
        ("DATETIME", "timestamp"),
        ("JSON", "jsonb"),
        ("JSONB", "json"),
        ("ENUM", "varchar(5)"),
        ("Enum", "varchar"),
    ],
)
def test_pg_type_matches_known_aliases(sa_type: str, pg_type: str) -> None:
    assert _pg_type_matches(sa_type, pg_type)


@pytest.mark.parametrize(
    "sa_type, pg_type",
    [
        ("INTEGER", "text"),
        ("UUID", "integer"),
        ("BOOLEAN", "varchar"),
        ("UNKNOWN_TYPE", "something_else"),
    ],
)
def test_pg_type_matches_rejects_incompatible(sa_type: str, pg_type: str) -> None:
    assert not _pg_type_matches(sa_type, pg_type)


def test_pg_type_matches_unknown_type_exact_match() -> None:
    assert _pg_type_matches("mytype", "mytype")


def test_pg_type_matches_strips_length_suffix() -> None:
    assert _pg_type_matches("VARCHAR", "varchar(255)")
    assert _pg_type_matches("NUMERIC", "numeric(10,2)")


# ---------------------------------------------------------------------------
# _is_autoindex
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["users_pkey", "api_keys_key_hash_key"])
def test_is_autoindex_true(name: str) -> None:
    assert _is_autoindex(name)


@pytest.mark.parametrize("name", ["idx_users_username", "uq_workflows_user_id"])
def test_is_autoindex_false(name: str) -> None:
    assert not _is_autoindex(name)


# ---------------------------------------------------------------------------
# _check_one_column
# ---------------------------------------------------------------------------


def _make_model_col(sa_type_name: str, nullable: bool) -> MagicMock:
    col = MagicMock()
    col.type = MagicMock()
    type(col.type).__name__ = sa_type_name
    col.nullable = nullable
    return col


def test_check_one_column_no_issues() -> None:
    type_m: list[str] = []
    null_m: list[str] = []
    model_col = _make_model_col("AutoString", True)
    db_col = {"type": _StrMock("varchar(50)"), "nullable": True}
    _check_one_column("t", "c", model_col, db_col, type_m, null_m)
    assert not type_m
    assert not null_m


def test_check_one_column_type_mismatch() -> None:
    type_m: list[str] = []
    null_m: list[str] = []
    model_col = _make_model_col("INTEGER", True)
    db_col = {"type": _StrMock("text"), "nullable": True}
    _check_one_column("t", "c", model_col, db_col, type_m, null_m)
    assert len(type_m) == 1
    assert "t.c" in type_m[0]


def test_check_one_column_nullable_mismatch() -> None:
    type_m: list[str] = []
    null_m: list[str] = []
    model_col = _make_model_col("AutoString", False)
    db_col = {"type": _StrMock("varchar"), "nullable": True}
    _check_one_column("t", "c", model_col, db_col, type_m, null_m)
    assert len(null_m) == 1
    assert "t.c" in null_m[0]


# ---------------------------------------------------------------------------
# _check_columns
# ---------------------------------------------------------------------------


def _make_inspector_with_columns(cols: list[dict[str, Any]]) -> MagicMock:
    inspector = MagicMock()
    inspector.get_columns.return_value = cols
    return inspector


def _make_model_table_with_columns(col_defs: list[tuple[str, str, bool]]) -> MagicMock:
    """col_defs: [(name, sa_type_name, nullable), ...]"""
    table = MagicMock()
    model_cols: list[MagicMock] = []
    for name, sa_type_name, nullable in col_defs:
        col = MagicMock()
        col.name = name
        col.type = MagicMock()
        type(col.type).__name__ = sa_type_name
        col.nullable = nullable
        model_cols.append(col)
    table.columns = model_cols
    return table


def test_check_columns_missing_column() -> None:
    inspector = _make_inspector_with_columns([{"name": "id", "type": _StrMock("uuid"), "nullable": False}])
    model_table = _make_model_table_with_columns([("id", "UUID", False), ("extra_col", "AutoString", True)])
    missing: list[str] = []
    extra: list[str] = []
    _check_columns(inspector, "t", model_table, missing, extra, [], [])
    assert "t.extra_col" in missing
    assert not extra


def test_check_columns_extra_column() -> None:
    inspector = _make_inspector_with_columns(
        [
            {"name": "id", "type": _StrMock("uuid"), "nullable": False},
            {"name": "legacy", "type": _StrMock("text"), "nullable": True},
        ]
    )
    model_table = _make_model_table_with_columns([("id", "UUID", False)])
    missing: list[str] = []
    extra: list[str] = []
    _check_columns(inspector, "t", model_table, missing, extra, [], [])
    assert "t.legacy" in extra
    assert not missing


# ---------------------------------------------------------------------------
# _check_indexes
# ---------------------------------------------------------------------------


def _make_inspector_with_indexes(indexes: list[dict[str, Any]]) -> MagicMock:
    inspector = MagicMock()
    inspector.get_indexes.return_value = indexes
    return inspector


def _make_model_table_with_indexes(names: list[str]) -> MagicMock:
    table = MagicMock()
    idxs: list[MagicMock] = []
    for name in names:
        idx = MagicMock()
        idx.name = name
        idxs.append(idx)
    table.indexes = idxs
    return table


def test_check_indexes_missing_index() -> None:
    inspector = _make_inspector_with_indexes([])
    model_table = _make_model_table_with_indexes(["idx_users_email"])
    missing: list[str] = []
    extra: list[str] = []
    _check_indexes(inspector, "users", model_table, missing, extra)
    assert "users: idx_users_email" in missing
    assert not extra


def test_check_indexes_extra_index() -> None:
    inspector = _make_inspector_with_indexes([{"name": "idx_old_unused"}])
    model_table = _make_model_table_with_indexes([])
    missing: list[str] = []
    extra: list[str] = []
    _check_indexes(inspector, "users", model_table, missing, extra)
    assert "users: idx_old_unused" in extra
    assert not missing


def test_check_indexes_autoindex_ignored() -> None:
    inspector = _make_inspector_with_indexes([{"name": "users_pkey"}, {"name": "idx_users_email"}])
    model_table = _make_model_table_with_indexes(["idx_users_email"])
    missing: list[str] = []
    extra: list[str] = []
    _check_indexes(inspector, "users", model_table, missing, extra)
    assert not missing
    assert not extra


# ---------------------------------------------------------------------------
# verify_schema (unit — mocks inspect())
# ---------------------------------------------------------------------------


def _make_full_inspector(
    table_names: list[str],
    columns_by_table: dict[str, list[dict[str, Any]]],
    indexes_by_table: dict[str, list[dict[str, Any]]],
) -> MagicMock:
    def _get_columns(t: str, *, schema: str) -> list[dict[str, Any]]:
        assert schema == "public"
        return columns_by_table.get(t, [])

    def _get_indexes(t: str, *, schema: str) -> list[dict[str, Any]]:
        assert schema == "public"
        return indexes_by_table.get(t, [])

    inspector = MagicMock()
    inspector.get_table_names.return_value = table_names
    inspector.get_columns.side_effect = _get_columns
    inspector.get_indexes.side_effect = _get_indexes
    return inspector


def test_verify_schema_detects_missing_table() -> None:
    from sqlalchemy.sql.schema import Table as _Table
    from sqlmodel import SQLModel

    inspector = _make_full_inspector([], {}, {})
    fake_table = MagicMock(spec=_Table)
    fake_table.columns = []
    fake_table.indexes = []

    with (
        patch("filomesa.infrastructure.database.schema_verification.inspect", return_value=inspector),
        patch.object(SQLModel.metadata, "tables", {"missing_table": fake_table}),
    ):
        drift = verify_schema(MagicMock())

    assert "missing_table" in drift.missing_tables


def test_verify_schema_detects_extra_table() -> None:
    from sqlmodel import SQLModel

    inspector = _make_full_inspector(["extra_table"], {}, {})

    empty: dict[str, Any] = {}
    with (
        patch("filomesa.infrastructure.database.schema_verification.inspect", return_value=inspector),
        patch.object(SQLModel.metadata, "tables", empty),
    ):
        drift = verify_schema(MagicMock())

    assert "extra_table" in drift.extra_tables


def test_verify_schema_excludes_only_public_alembic_version() -> None:
    from sqlmodel import SQLModel

    inspector = _make_full_inspector(["alembic_version"], {}, {})
    inspector.get_schema_names.return_value = ["public", "audit"]

    def table_names(*, schema: str) -> list[str]:
        return ["alembic_version"] if schema in {"public", "audit"} else []

    inspector.get_table_names.side_effect = table_names

    empty: dict[str, Any] = {}
    with (
        patch("filomesa.infrastructure.database.schema_verification.inspect", return_value=inspector),
        patch.object(SQLModel.metadata, "tables", empty),
    ):
        drift = verify_schema(MagicMock())

    assert drift.extra_tables == ["audit.alembic_version"]


def test_verify_schema_keeps_other_public_tables_as_drift() -> None:
    from sqlmodel import SQLModel

    inspector = _make_full_inspector(["alembic_versions"], {}, {})
    inspector.get_schema_names.return_value = ["public"]

    empty: dict[str, Any] = {}
    with (
        patch("filomesa.infrastructure.database.schema_verification.inspect", return_value=inspector),
        patch.object(SQLModel.metadata, "tables", empty),
    ):
        drift = verify_schema(MagicMock())

    assert drift.extra_tables == ["alembic_versions"]


def test_verify_schema_no_drift_when_tables_match() -> None:
    from sqlalchemy.sql.schema import Table as _Table
    from sqlmodel import SQLModel

    col = MagicMock()
    col.name = "id"
    col.type = MagicMock()
    type(col.type).__name__ = "UUID"
    col.nullable = False

    fake_table = MagicMock(spec=_Table)
    fake_table.columns = [col]
    fake_table.indexes = []

    db_col = {"name": "id", "type": _StrMock("uuid"), "nullable": False}
    inspector = _make_full_inspector(["users"], {"users": [db_col]}, {})

    with (
        patch("filomesa.infrastructure.database.schema_verification.inspect", return_value=inspector),
        patch.object(SQLModel.metadata, "tables", {"users": fake_table}),
    ):
        drift = verify_schema(MagicMock())

    assert not drift.has_drift
