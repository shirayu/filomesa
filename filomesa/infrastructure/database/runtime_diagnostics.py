"""Read-only runtime database probes for administrator diagnostics."""

import asyncio
import logging
from typing import cast

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.infrastructure.config.database_defaults import DATABASE_PROBE_TIMEOUT_SECONDS
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.database_role_binding import bind_database_role
from filomesa.infrastructure.database.migrations import (
    DatabaseMigrationState,
    inspect_database_migration_state,
    load_migration_revision_contract,
)
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId

logger = logging.getLogger(__name__)


class RuntimeDatabaseInfo(BaseModel):
    """PostgreSQL server version and migration state read as the runtime role."""

    model_config = ConfigDict(frozen=True)

    engine_version: str
    migration: DatabaseMigrationState


async def probe_runtime_database_connection(
    db_manager: DatabaseManager,
    timeout_seconds: DurationSeconds = DATABASE_PROBE_TIMEOUT_SECONDS,
) -> bool:
    """Return whether a runtime-role-bound read-only `SELECT 1` succeeds in time."""

    async def _probe() -> None:
        async with AsyncSession(db_manager.engine) as session:
            await bind_database_role(session, DatabaseRoleId.RUNTIME)
            await session.execute(select(1))

    try:
        await asyncio.wait_for(_probe(), timeout=timeout_seconds)
    except Exception:
        logger.error("Runtime database connection probe failed")
        return False
    return True


async def read_runtime_database_info(
    db_manager: DatabaseManager,
    timeout_seconds: DurationSeconds = DATABASE_PROBE_TIMEOUT_SECONDS,
) -> RuntimeDatabaseInfo | None:
    """Read engine version and migration state, or None when the database is unavailable.

    A broken checked-in Alembic graph is a repository defect, not database unavailability,
    so it is loaded first and raised to the caller.
    """
    load_migration_revision_contract()

    async def _read() -> RuntimeDatabaseInfo:
        async with AsyncSession(db_manager.engine) as session:
            await bind_database_role(session, DatabaseRoleId.RUNTIME)
            # lint: raw-sql-exempt - PostgreSQL SHOW returns server version for operator diagnostics.
            engine_version = cast(str, (await session.execute(text("SHOW server_version"))).scalar_one())
            connection = await session.connection()
            migration = await connection.run_sync(inspect_database_migration_state)
        return RuntimeDatabaseInfo(engine_version=engine_version, migration=migration)

    try:
        return await asyncio.wait_for(_read(), timeout=timeout_seconds)
    except Exception:
        logger.error("Runtime database information probe failed")
        return None
