"""Alembic revision ownership and read-only database revision checks."""

from __future__ import annotations

from collections.abc import Collection
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.database_role_binding import bind_database_role
from filomesa.infrastructure.database.runtime_write_contract import (
    RUNTIME_DATABASE_ROLE,
    DatabaseRoleId,
)

ALEMBIC_CONFIG_PATH = Path(__file__).resolve().parents[3] / "alembic.ini"
ALEMBIC_VERSION_SCHEMA = "public"
ALEMBIC_VERSION_TABLE = "alembic_version"

MigrationRevision = Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9_]+$")]


class MigrationHeadStatus(StrEnum):
    """Closed database revision comparison outcomes."""

    CURRENT = "current"
    UNVERSIONED = "unversioned"
    KNOWN_OLDER = "known_older"
    UNKNOWN = "unknown"
    MULTIPLE = "multiple"


class DatabaseMigrationState(BaseModel):
    """Read-only comparison of repository head and database revision state."""

    model_config = ConfigDict(frozen=True)

    status: MigrationHeadStatus
    expected_head: MigrationRevision
    current_revisions: tuple[MigrationRevision, ...]

    @property
    def is_current(self) -> bool:
        return self.status is MigrationHeadStatus.CURRENT


class MigrationRevisionContract(BaseModel):
    """Loadable single-head revision graph contract."""

    model_config = ConfigDict(frozen=True)

    head: MigrationRevision
    known_revisions: frozenset[MigrationRevision]


def load_migration_revision_contract(config_path: Path = ALEMBIC_CONFIG_PATH) -> MigrationRevisionContract:
    """Load the checked-in Alembic graph and require exactly one head."""
    script = ScriptDirectory.from_config(_alembic_config(config_path))
    heads = tuple(script.get_heads())
    if len(heads) != 1:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            f"Expected exactly one Alembic head, found {len(heads)}",
        )
    known_revisions = frozenset(revision.revision for revision in script.walk_revisions())
    return MigrationRevisionContract(head=heads[0], known_revisions=known_revisions)


def classify_database_migration_state(
    *,
    expected_head: str,
    current_revisions: Collection[str],
    known_revisions: Collection[str],
) -> DatabaseMigrationState:
    """Classify literal database revision rows against a loaded graph."""
    current = tuple(sorted(current_revisions))
    sole_current = next(iter(current), None)
    if not current:
        status = MigrationHeadStatus.UNVERSIONED
    elif len(current) > 1:
        status = MigrationHeadStatus.MULTIPLE
    elif sole_current == expected_head:
        status = MigrationHeadStatus.CURRENT
    elif sole_current in known_revisions:
        status = MigrationHeadStatus.KNOWN_OLDER
    else:
        status = MigrationHeadStatus.UNKNOWN
    return DatabaseMigrationState(
        status=status,
        expected_head=expected_head,
        current_revisions=current,
    )


def inspect_database_migration_state(
    connection: Connection,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> DatabaseMigrationState:
    """Read the database version table without creating or updating it."""
    contract = load_migration_revision_contract(config_path)
    migration_context = MigrationContext.configure(
        connection,
        opts={
            "version_table": ALEMBIC_VERSION_TABLE,
            "version_table_schema": ALEMBIC_VERSION_SCHEMA,
        },
    )
    return classify_database_migration_state(
        expected_head=contract.head,
        current_revisions=migration_context.get_current_heads(),
        known_revisions=contract.known_revisions,
    )


async def check_database_migration_head(db_manager: DatabaseManager) -> DatabaseMigrationState:
    """Check revision state using the connection's existing provisioning authority."""
    async with db_manager.engine.connect() as connection:
        return await connection.run_sync(inspect_database_migration_state)


async def check_runtime_database_migration_head(db_manager: DatabaseManager) -> DatabaseMigrationState:
    """Check revision state after binding the runtime capability role."""
    async with AsyncSession(db_manager.engine) as session:
        await bind_database_role(session, DatabaseRoleId.RUNTIME)
        connection = await session.connection()
        return await connection.run_sync(inspect_database_migration_state)


def public_database_is_empty(connection: Connection) -> bool:
    """Return whether public has no application or Alembic tables."""
    return not inspect(connection).get_table_names(schema=ALEMBIC_VERSION_SCHEMA)


def database_migration_version_table_exists(connection: Connection) -> bool:
    """Return whether the public Alembic version table already exists."""
    return inspect(connection).has_table(ALEMBIC_VERSION_TABLE, schema=ALEMBIC_VERSION_SCHEMA)


def stamp_database_head(
    connection: Connection,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> None:
    """Stamp the sole head and normalize the runtime version-table ACL atomically."""
    contract = load_migration_revision_contract(config_path)
    if database_migration_version_table_exists(connection):
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "Fresh database finalization found existing Alembic version state",
        )

    config = _alembic_config(config_path)
    config.attributes["connection"] = connection
    command.stamp(config, contract.head)
    normalize_migration_version_permissions(connection)


def normalize_migration_version_permissions(connection: Connection) -> None:
    """Keep revision visibility read-only for runtime while provisioning owns mutation."""
    # lint: raw-sql-exempt - PostgreSQL grants control Alembic revision-table visibility by role.
    connection.execute(
        text(
            f"REVOKE ALL ON TABLE {ALEMBIC_VERSION_SCHEMA}.{ALEMBIC_VERSION_TABLE} FROM PUBLIC, {RUNTIME_DATABASE_ROLE}"
        )
    )
    # lint: raw-sql-exempt - PostgreSQL grants control Alembic revision-table visibility by role.
    connection.execute(
        text(f"GRANT SELECT ON TABLE {ALEMBIC_VERSION_SCHEMA}.{ALEMBIC_VERSION_TABLE} TO {RUNTIME_DATABASE_ROLE}")
    )


def upgrade_database_to_head(
    connection: Connection,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> None:
    """Run the checked-in upgrade graph through the caller-owned connection."""
    contract = load_migration_revision_contract(config_path)
    config = _alembic_config(config_path)
    config.attributes["connection"] = connection
    command.upgrade(config, contract.head)


def migration_path_to_head(
    current_revision: str,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> tuple[MigrationRevision, ...]:
    """Return the sole forward revision path without executing migration operations."""
    contract = load_migration_revision_contract(config_path)
    if current_revision == contract.head:
        return ()
    if current_revision not in contract.known_revisions:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            f"Database revision {current_revision!r} is not present in the Alembic graph",
        )

    script = ScriptDirectory.from_config(_alembic_config(config_path))
    descending_path: list[MigrationRevision] = []
    cursor = contract.head
    visited: set[str] = set()
    while cursor != current_revision:
        if cursor in visited:
            raise AppException(
                DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                "Alembic revision path contains a cycle",
            )
        visited.add(cursor)
        revision = script.get_revision(cursor)
        if not isinstance(revision.down_revision, str):
            raise AppException(
                DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                f"No sole Alembic path exists from {current_revision!r} to {contract.head!r}",
            )
        descending_path.append(revision.revision)
        cursor = revision.down_revision
    return tuple(reversed(descending_path))


def format_migration_head_failure(state: DatabaseMigrationState) -> str:
    """Return state-specific operator remediation without database credentials."""
    actual = ",".join(state.current_revisions) if state.current_revisions else "none"
    if state.status is MigrationHeadStatus.UNKNOWN:
        return "\n".join(
            (
                "Database migration revision is not present in this application's migration graph.",
                f"Status: {state.status.value}",
                f"Expected revision: {state.expected_head}",
                f"Actual revision: {actual}",
                "Next steps:",
                "1. Confirm that the application image matches the database release; for development Compose, rebuild "
                "the application image and retry verification.",
                "2. If the revision remains unknown with the matching image, stop and use a reviewed migration or "
                "cutover procedure.",
                "Do not initialize, stamp, or recreate a retained database based only on this message.",
            )
        )
    if state.status is MigrationHeadStatus.MULTIPLE:
        return "\n".join(
            (
                "Database has multiple migration revisions and cannot be upgraded automatically.",
                f"Status: {state.status.value}",
                f"Expected revision: {state.expected_head}",
                f"Actual revisions: {actual}",
                "Next steps:",
                "1. Stop application writers and inspect the database against a confirmed backup.",
                "2. Use a reviewed migration or cutover procedure; do not stamp or recreate a retained database "
                "automatically.",
            )
        )
    if state.status is MigrationHeadStatus.KNOWN_OLDER:
        return "\n".join(
            (
                "Database migration revision is not current.",
                f"Status: {state.status.value}",
                f"Expected revision: {state.expected_head}",
                f"Actual revision: {actual}",
                "Next steps:",
                "1. Plan the retained-database upgrade with `task db:upgrade -- plan`.",
                "2. Stop application writers before applying the upgrade:",
                "   `task db:upgrade -- apply --confirm-quiesced`.",
            )
        )
    return "\n".join(
        (
            "Database migration revision is not current.",
            f"Status: {state.status.value}",
            f"Expected revision: {state.expected_head}",
            f"Actual revision: {actual}",
            "Next steps:",
            "1. Recreate disposable databases with `task db:setup:database`.",
            "2. Retained databases require the reviewed migration or cutover workflow before server startup.",
        )
    )


def _alembic_config(config_path: Path) -> Config:
    config = Config(str(config_path))
    config.set_main_option("script_location", str(config_path.parent / "database_migrations"))
    return config
