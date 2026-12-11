"""Live database schema verification against SQLModel metadata."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Inspector, inspect
from sqlalchemy.engine import Connection
from sqlalchemy.sql.schema import Column, Table
from sqlmodel import SQLModel

logger = logging.getLogger(__name__)

# PostgreSQL type strings returned by the inspector mapped to the SQLAlchemy
# type class names we use in models.  Multiple pg strings may map to the same
# SA type, and a single pg string may be accepted by several SA types.
_VARCHAR_PG_TYPES = frozenset({"character varying", "varchar", "text"})

_PG_TYPE_ALIASES: dict[str, frozenset[str]] = {
    "BIGINTEGER": frozenset({"bigint"}),
    # SQLModel uses AutoString (a TypeDecorator) for plain str fields;
    # PostgreSQL stores these as varchar or text.
    "AUTOSTRING": _VARCHAR_PG_TYPES,
    "STRING": _VARCHAR_PG_TYPES,
    "VARCHAR": _VARCHAR_PG_TYPES,
    "TEXT": _VARCHAR_PG_TYPES,
    "INTEGER": frozenset({"integer", "int4", "int"}),
    "BIGINT": frozenset({"bigint", "int8"}),
    "BOOLEAN": frozenset({"boolean", "bool"}),
    "FLOAT": frozenset({"double precision", "float8", "real", "float4"}),
    "NUMERIC": frozenset({"numeric", "decimal"}),
    "UUID": frozenset({"uuid"}),
    "DATETIME": frozenset({"timestamp with time zone", "timestamptz", "timestamp without time zone", "timestamp"}),
    "JSON": frozenset({"json", "jsonb"}),
    "JSONB": frozenset({"jsonb", "json"}),
    # StrEnum fields use the SQLAlchemy Enum type. PostgreSQL stores them as a
    # NATIVE enum type (information_schema data_type = USER-DEFINED), whose labels
    # are the enum MEMBER NAMES (uppercase, e.g. ASSISTANT), not the StrEnum
    # .value (lowercase, e.g. "assistant"). The inspector still reports the
    # column type as VARCHAR(n), so it matches the varchar aliases here.
    # NOTE: raw SQL must compare against the uppercase member-name labels
    #   (e.g. role = 'ASSISTANT'); the lowercase .value only works through the ORM.
    "ENUM": _VARCHAR_PG_TYPES,
}

# PostgreSQL auto-creates indexes for PRIMARY KEY and UNIQUE constraints.
# These are not declared explicitly in SQLModel and must not be treated as drift.
_AUTOINDEX_SUFFIXES = ("_pkey", "_key")
_PUBLIC_SCHEMA = "public"
_ALEMBIC_OWNER_TABLE = "alembic_version"
_IGNORED_SCHEMAS = frozenset({"information_schema"})


class SchemaDrift(BaseModel):
    """Differences between the live database schema and SQLModel metadata."""

    model_config = ConfigDict(frozen=True)

    missing_tables: list[str] = []
    extra_tables: list[str] = []
    missing_columns: list[str] = []
    extra_columns: list[str] = []
    column_type_mismatches: list[str] = []
    column_nullable_mismatches: list[str] = []
    missing_indexes: list[str] = []
    extra_indexes: list[str] = []

    @property
    def has_drift(self) -> bool:
        return bool(
            self.missing_tables
            or self.extra_tables
            or self.missing_columns
            or self.extra_columns
            or self.column_type_mismatches
            or self.column_nullable_mismatches
            or self.missing_indexes
            or self.extra_indexes
        )

    def log_all(self) -> None:
        for item in self.missing_tables:
            logger.error("Schema drift – missing table: %s", item)
        for item in self.extra_tables:
            logger.error("Schema drift – unexpected table: %s", item)
        for item in self.missing_columns:
            logger.error("Schema drift – missing column: %s", item)
        for item in self.extra_columns:
            logger.error("Schema drift – unexpected column: %s", item)
        for item in self.column_type_mismatches:
            logger.error("Schema drift – column type mismatch: %s", item)
        for item in self.column_nullable_mismatches:
            logger.error("Schema drift – column nullable mismatch: %s", item)
        for item in self.missing_indexes:
            logger.error("Schema drift – missing index: %s", item)
        for item in self.extra_indexes:
            logger.error("Schema drift – unexpected index: %s", item)

    def remediation_message(self) -> str:
        """Return remediation guidance matched to the detected drift."""
        messages: list[str] = []
        if (
            self.missing_tables
            or self.missing_columns
            or self.column_type_mismatches
            or self.column_nullable_mismatches
            or self.missing_indexes
        ):
            messages.append(
                "Missing or incompatible schema objects indicate the database was not initialized with the "
                "current provisioning path; recreate or initialize the database with `task db:setup:database` for "
                "disposable volumes, or restore the current schema with the provisioning owner."
            )
        if self.extra_tables or self.extra_columns or self.extra_indexes:
            messages.append(
                "Unexpected schema objects indicate a database/code version mismatch; "
                "verify the database URL and branch."
            )
        return " ".join(messages)


def verify_schema(conn: Connection) -> SchemaDrift:
    """Compare the live DB schema against SQLModel metadata and return all differences.

    Checks:
    - Tables: no missing, no extra
    - Columns: no missing, no extra, compatible types, matching nullability
    - Indexes: no missing, no extra (auto-generated PK/unique indexes are excluded)
    """
    inspector: Inspector = inspect(conn)  # pyright: ignore[reportAssignmentType]  # inspect() returns Inspector when given a Connection
    db_tables: set[str] = set(inspector.get_table_names(schema=_PUBLIC_SCHEMA))
    db_tables.discard(_ALEMBIC_OWNER_TABLE)
    model_tables: dict[str, Table] = {
        name: table  # pyright: ignore[reportAssignmentType]  # SQLModel.metadata.tables values are Table instances
        for name, table in SQLModel.metadata.tables.items()
        if not name.startswith("_")
    }
    missing_columns: list[str] = []
    extra_columns: list[str] = []
    type_mismatches: list[str] = []
    nullable_mismatches: list[str] = []
    missing_indexes: list[str] = []
    extra_indexes: list[str] = []

    for table_name, model_table in sorted(model_tables.items()):
        if table_name not in db_tables:
            continue
        _check_columns(
            inspector, table_name, model_table, missing_columns, extra_columns, type_mismatches, nullable_mismatches
        )
        _check_indexes(inspector, table_name, model_table, missing_indexes, extra_indexes)

    return SchemaDrift(
        missing_tables=sorted(set(model_tables) - db_tables),
        extra_tables=sorted(db_tables - set(model_tables)) + _unexpected_non_public_tables(inspector),
        missing_columns=missing_columns,
        extra_columns=extra_columns,
        column_type_mismatches=type_mismatches,
        column_nullable_mismatches=nullable_mismatches,
        missing_indexes=missing_indexes,
        extra_indexes=extra_indexes,
    )


def _unexpected_non_public_tables(inspector: Inspector) -> list[str]:
    unexpected: list[str] = []
    for schema_name in sorted(inspector.get_schema_names()):
        if schema_name == _PUBLIC_SCHEMA or schema_name in _IGNORED_SCHEMAS or schema_name.startswith("pg_"):
            continue
        unexpected.extend(
            f"{schema_name}.{table_name}" for table_name in sorted(inspector.get_table_names(schema=schema_name))
        )
    return unexpected


def _check_columns(
    inspector: Inspector,
    table_name: str,
    model_table: Table,
    missing: list[str],
    extra: list[str],
    type_mismatches: list[str],
    nullable_mismatches: list[str],
) -> None:
    db_cols: dict[str, Any] = {col["name"]: col for col in inspector.get_columns(table_name, schema=_PUBLIC_SCHEMA)}
    model_cols: dict[str, Column[Any]] = {col.name: col for col in model_table.columns}

    for col in sorted(set(model_cols) - set(db_cols)):
        missing.append(f"{table_name}.{col}")
    for col in sorted(set(db_cols) - set(model_cols)):
        extra.append(f"{table_name}.{col}")

    for col_name in sorted(set(model_cols) & set(db_cols)):
        _check_one_column(
            table_name, col_name, model_cols[col_name], db_cols[col_name], type_mismatches, nullable_mismatches
        )


def _check_one_column(
    table_name: str,
    col_name: str,
    model_col: Column[Any],
    db_col: dict[str, Any],
    type_mismatches: list[str],
    nullable_mismatches: list[str],
) -> None:
    sa_type = type(model_col.type).__name__
    pg_type = str(db_col.get("type", "")).lower()
    if not _pg_type_matches(sa_type, pg_type):
        type_mismatches.append(f"{table_name}.{col_name}: expected {sa_type!r}, got {pg_type!r}")
    model_nullable = bool(model_col.nullable)
    db_nullable = bool(db_col.get("nullable", True))
    if model_nullable != db_nullable:
        nullable_mismatches.append(
            f"{table_name}.{col_name}: expected nullable={model_nullable}, got nullable={db_nullable}"
        )


def _check_indexes(
    inspector: Inspector,
    table_name: str,
    model_table: Table,
    missing: list[str],
    extra: list[str],
) -> None:
    db_indexes: set[str] = {
        str(idx["name"])
        for idx in inspector.get_indexes(table_name, schema=_PUBLIC_SCHEMA)
        if idx.get("name") and not idx.get("duplicates_constraint") and not _is_autoindex(str(idx["name"]))
    }
    model_indexes: set[str] = {idx.name for idx in model_table.indexes if idx.name and not _is_autoindex(idx.name)}
    for idx in sorted(model_indexes - db_indexes):
        missing.append(f"{table_name}: {idx}")
    for idx in sorted(db_indexes - model_indexes):
        extra.append(f"{table_name}: {idx}")


def _pg_type_matches(sa_type_name: str, pg_type_str: str) -> bool:
    # Strip length/precision suffix: "varchar(50)" → "varchar", "numeric(10,2)" → "numeric"
    normalized = pg_type_str.strip().lower().split("(")[0].strip()
    aliases = _PG_TYPE_ALIASES.get(sa_type_name.upper())
    if aliases:
        return normalized in aliases
    return normalized == sa_type_name.lower()


def _is_autoindex(index_name: str) -> bool:
    return any(index_name.endswith(suffix) for suffix in _AUTOINDEX_SUFFIXES)
