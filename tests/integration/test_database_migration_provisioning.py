"""Fresh-only database revision registration integration tests."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.provisioning import DatabaseProvisioningManager
from tests.integration.conftest import build_settings


@pytest.mark.asyncio
async def test_non_empty_unversioned_database_is_not_implicitly_stamped(
    uninitialized_database_url: str,
) -> None:
    db_manager = DatabaseManager(uninitialized_database_url)
    try:
        async with db_manager.engine.begin() as connection:
            await connection.execute(text("CREATE TABLE public.preexisting_table (id integer PRIMARY KEY)"))
        manager = DatabaseProvisioningManager(db_manager, build_settings(uninitialized_database_url))

        assert await manager.initialize_database() is None

        async with db_manager.engine.connect() as connection:
            assert await connection.scalar(text("SELECT to_regclass('public.preexisting_table')")) is not None
            assert await connection.scalar(text("SELECT to_regclass('public.alembic_version')")) is None
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_versioned_database_is_not_accepted_by_fresh_init(
    uninitialized_database_url: str,
) -> None:
    db_manager = DatabaseManager(uninitialized_database_url)
    try:
        async with db_manager.engine.begin() as connection:
            await connection.execute(text("CREATE TABLE public.alembic_version (version_num varchar(32) PRIMARY KEY)"))
            await connection.execute(
                text("INSERT INTO public.alembic_version (version_num) VALUES ('fixture_revision')")
            )
        manager = DatabaseProvisioningManager(db_manager, build_settings(uninitialized_database_url))

        assert await manager.initialize_database() is None

        async with db_manager.engine.connect() as connection:
            assert await connection.scalar(text("SELECT version_num FROM public.alembic_version")) == "fixture_revision"
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_adminless_fresh_provisioning_stamps_the_current_head(
    uninitialized_database_url: str,
) -> None:
    """Adminless `initialize_database()` must reach a PENDING, current-head database on its own."""
    from filomesa.infrastructure.database.migrations import load_migration_revision_contract

    db_manager = DatabaseManager(uninitialized_database_url)
    manager = DatabaseProvisioningManager(db_manager, build_settings(uninitialized_database_url))
    try:
        initialized = await manager.initialize_database()
        assert initialized is not None

        async with db_manager.engine.connect() as connection:
            revision = await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            assert revision == load_migration_revision_contract().head
            installation = (
                await connection.execute(
                    text("SELECT status, completed_at FROM public.installation_state WHERE id = 1")
                )
            ).one()
            assert tuple(installation) == ("PENDING", None)
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_finalize_failure_before_admin_creation_does_not_change_revision_or_status(
    uninitialized_database_url: str,
) -> None:
    """A finalize failure (no admin) must not touch the already-stamped head or PENDING status."""
    db_manager = DatabaseManager(uninitialized_database_url)
    manager = DatabaseProvisioningManager(db_manager, build_settings(uninitialized_database_url))
    try:
        initialized = await manager.initialize_database()
        assert initialized is not None

        async with db_manager.engine.connect() as connection:
            revision_before = await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            status_before = await connection.scalar(text("SELECT status FROM public.installation_state WHERE id = 1"))

        assert await manager.finalize_database(initialized) is False

        async with db_manager.engine.connect() as connection:
            revision_after = await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            status_after = await connection.scalar(text("SELECT status FROM public.installation_state WHERE id = 1"))
            assert revision_after == revision_before
            assert status_after == status_before == "PENDING"
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_fresh_provisioning_creates_import_source_hash_schema_without_revision_upgrade(
    uninitialized_database_url: str,
) -> None:
    """The root revision is a no-op, so metadata alone must create the column and its unique index."""
    db_manager = DatabaseManager(uninitialized_database_url)
    manager = DatabaseProvisioningManager(db_manager, build_settings(uninitialized_database_url))
    try:
        assert await manager.initialize_database() is not None

        async with db_manager.engine.connect() as connection:
            column = await connection.scalar(
                text(
                    "SELECT is_nullable FROM information_schema.columns WHERE table_schema = 'public' "
                    "AND table_name = 'chat_sessions' AND column_name = 'import_source_hash'"
                )
            )
            index_definition = await connection.scalar(
                text(
                    "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' "
                    "AND indexname = 'uq_chat_sessions_user_import_source_hash'"
                )
            )
        assert column == "YES"
        assert index_definition is not None
        assert "UNIQUE" in index_definition
        assert "(user_id, import_source_hash)" in index_definition
        assert "import_source_hash IS NOT NULL" in index_definition
    finally:
        await db_manager.close()
