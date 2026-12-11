"""Fresh database baseline provisioning acceptance tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.current_artifacts import PROTECTED_TABLE_OPERATIONS
from filomesa.infrastructure.database.migrations import load_migration_revision_contract
from filomesa.infrastructure.database.provisioning import DatabaseProvisioningManager
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadinessStatus,
    check_runtime_write_epoch_readiness,
)
from tests.integration.conftest import DatabaseIdentityTestCredentials, build_settings
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


@pytest.mark.asyncio
async def test_fresh_database_init_path_installs_current_tables_artifacts_and_permissions(
    uninitialized_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    db_manager = DatabaseManager(uninitialized_database_url)
    manager = DatabaseProvisioningManager(db_manager, build_settings(uninitialized_database_url))
    try:
        initialized = await manager.initialize_database()
        assert initialized is not None
        async with db_manager.engine.connect() as connection:
            installation = (
                await connection.execute(
                    text("SELECT status, completed_at FROM public.installation_state WHERE id = 1")
                )
            ).one()
            assert tuple(installation) == ("PENDING", None)
        async with AsyncSession(db_manager.engine) as session:
            from filomesa.infrastructure.database.models import User, UserRole

            session.add(
                User(
                    username="fresh_baseline_admin",
                    email=None,
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            await session.commit()
        assert await manager.finalize_database(initialized) is True

        async with db_manager.engine.connect() as connection:
            tables = (
                await connection.execute(
                    text(
                        """
                        SELECT to_regclass('public.chat_sessions') IS NOT NULL,
                               to_regclass('public.runtime_write_epochs') IS NOT NULL,
                               to_regclass('public.runtime_preflight_artifacts') IS NOT NULL
                        """
                    )
                )
            ).one()
            assert tuple(tables) == (True, True, True)

            artifact_presence = (
                await connection.execute(
                    text(
                        """
                        SELECT
                            EXISTS (
                                SELECT 1
                                FROM pg_proc
                                WHERE proname = 'current_runtime_write_epoch_readiness'
                            ),
                            EXISTS (
                                SELECT 1
                                FROM pg_proc
                                WHERE proname = 'cutover_migrate_entrypoint'
                            ),
                            (
                                SELECT count(*)
                                FROM pg_trigger
                                WHERE tgname LIKE 'trg_runtime_epoch_%'
                                  AND NOT tgisinternal
                            )
                        """
                    )
                )
            ).one()
            assert artifact_presence[0] is True
            assert artifact_presence[1] is True
            assert artifact_presence[2] == len(PROTECTED_TABLE_OPERATIONS)

            revision = await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            assert revision == load_migration_revision_contract().head
    finally:
        await db_manager.close()

    runtime_url = database_identity_test_credentials.runtime_url(uninitialized_database_url)
    readiness = await check_runtime_write_epoch_readiness(
        runtime_url,
        epoch_token=SecretStr(TEST_RUNTIME_WRITE_TOKEN),
    )
    assert readiness.status is RuntimeWriteEpochReadinessStatus.MATCH
    runtime_engine = create_async_engine(runtime_url, hide_parameters=True)
    try:
        async with runtime_engine.connect() as connection:
            revision = await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            assert revision == load_migration_revision_contract().head
            with pytest.raises(DBAPIError):
                await connection.execute(text("SELECT id FROM runtime_write_epochs"))
            with pytest.raises(DBAPIError):
                await connection.execute(text("UPDATE public.alembic_version SET version_num = 'forbidden'"))
    finally:
        await runtime_engine.dispose()
