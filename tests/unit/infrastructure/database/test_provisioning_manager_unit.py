"""Unit tests for database provisioning manager construction and unsupported URLs."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.provisioning import (
    DatabaseProvisioningManager,
    create_database_provisioning_manager,
)


def _make_settings(url: str) -> MagicMock:
    settings = MagicMock()
    settings.database.url = url
    return settings


class TestCreateDatabaseProvisioningManager:
    def test_returns_database_provisioning_manager_instance(self) -> None:
        """create_database_provisioning_manager should return a DatabaseProvisioningManager."""
        db_manager = MagicMock()
        settings = _make_settings("postgresql+asyncpg://user:pass@localhost/test")

        manager = create_database_provisioning_manager(db_manager, settings)

        assert isinstance(manager, DatabaseProvisioningManager)


class TestDatabaseProvisioningManagerUnsupportedUrl:
    def test_raises_not_implemented_for_unknown_scheme(self) -> None:
        """DatabaseProvisioningManager should raise NotImplementedError for unsupported DB URLs."""
        db_manager = MagicMock()
        settings = _make_settings("unsupported://localhost/test")

        with pytest.raises(AppException, match="No database provisioning backend registered"):
            DatabaseProvisioningManager(db_manager, settings)


class TestDatabaseProvisioningManagerDatabaseExists:
    def test_delegates_to_backend(self) -> None:
        """DatabaseProvisioningManager.database_exists should delegate to the active backend."""
        db_manager = MagicMock()
        settings = _make_settings("postgresql+asyncpg://user:pass@localhost/test")

        manager = DatabaseProvisioningManager(db_manager, settings)
        # PostgreSQLProvisioningBackend.database_exists always returns False
        assert manager.database_exists() is False


class TestDatabaseProvisioningManagerDatabaseEmpty:
    @pytest.mark.asyncio
    async def test_is_database_empty_delegates_to_backend(self) -> None:
        from unittest.mock import AsyncMock, patch

        db_manager = MagicMock()
        settings = _make_settings("postgresql+asyncpg://user:pass@localhost/test")
        manager = DatabaseProvisioningManager(db_manager, settings)
        with patch.object(manager._backend, "is_database_empty", new=AsyncMock(return_value=False)) as check_empty:
            assert await manager.is_database_empty() is False
        check_empty.assert_awaited_once_with()


class TestDatabaseProvisioningManagerCheckSchema:
    @pytest.mark.asyncio
    async def test_delegates_to_backend(self) -> None:
        """DatabaseProvisioningManager.check_schema should delegate to the active backend."""
        from unittest.mock import AsyncMock, patch

        from filomesa.infrastructure.database.schema_verification import SchemaDrift

        db_manager = MagicMock()
        settings = _make_settings("postgresql+asyncpg://user:pass@localhost/test")
        expected_drift = SchemaDrift(missing_tables=["some_table"])

        manager = DatabaseProvisioningManager(db_manager, settings)
        with patch.object(manager._backend, "check_schema", new=AsyncMock(return_value=expected_drift)):
            result = await manager.check_schema()

        assert result is expected_drift


class TestDatabaseProvisioningManagerAdminCheck:
    @pytest.mark.asyncio
    async def test_delegates_active_admin_check(self) -> None:
        from unittest.mock import AsyncMock, patch

        db_manager = MagicMock()
        settings = _make_settings("postgresql+asyncpg://user:pass@localhost/test")
        manager = DatabaseProvisioningManager(db_manager, settings)
        with patch.object(manager._backend, "check_active_admin_user", new=AsyncMock(return_value=True)) as check_admin:
            assert await manager.check_active_admin_user() is True
        check_admin.assert_awaited_once_with()


class TestDatabaseProvisioningManagerCheckMigrationHead:
    @pytest.mark.asyncio
    async def test_delegates_to_backend(self) -> None:
        """DatabaseProvisioningManager.check_migration_head should delegate to the active backend."""
        from unittest.mock import AsyncMock, patch

        from filomesa.infrastructure.database.migrations import classify_database_migration_state

        db_manager = MagicMock()
        settings = _make_settings("postgresql+asyncpg://user:pass@localhost/test")
        expected_state = classify_database_migration_state(
            expected_head="f6a7b8c9d0e1",
            current_revisions=("f6a7b8c9d0e1",),
            known_revisions={"d4e5f6a7b8c9", "e5f6a7b8c9d0", "f6a7b8c9d0e1"},
        )

        manager = DatabaseProvisioningManager(db_manager, settings)
        with patch.object(
            manager._backend,
            "check_migration_head",
            new=AsyncMock(return_value=expected_state),
        ) as check_head:
            result = await manager.check_migration_head()

        assert result is expected_state
        check_head.assert_awaited_once_with()
