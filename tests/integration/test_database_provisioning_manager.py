"""Tests for DatabaseProvisioningManager backend selection and health delegation."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.provisioning import DatabaseProvisioningManager
from tests.integration.conftest import build_settings


@pytest.mark.asyncio
async def test_database_provisioning_manager_selects_postgresql_backend() -> None:
    """DatabaseProvisioningManager should select PostgreSQLProvisioningBackend for PostgreSQL URLs."""
    settings = build_settings("postgresql+asyncpg://user:pass@localhost/test")
    db_manager = DatabaseManager(settings.database.url)

    manager = DatabaseProvisioningManager(db_manager, settings)

    assert manager._backend.__class__.__name__ == "PostgreSQLProvisioningBackend"
    await db_manager.close()


@pytest.mark.asyncio
async def test_database_provisioning_manager_unsupported_database_raises_error() -> None:
    """DatabaseProvisioningManager should raise NotImplementedError for unsupported database types."""
    settings = build_settings("unsupported://localhost/test")
    db_manager = DatabaseManager(settings.database.url)

    with pytest.raises(AppException, match="No database provisioning backend registered"):
        DatabaseProvisioningManager(db_manager, settings)

    await db_manager.close()


@pytest.mark.asyncio
async def test_database_provisioning_manager_check_database_health_delegates(
    postgres_test_database_url: str,
) -> None:
    """DatabaseProvisioningManager.check_database_health should delegate to backend."""
    settings = build_settings(postgres_test_database_url)
    db_manager = DatabaseManager(postgres_test_database_url)

    async with AsyncSession(db_manager.engine) as session:
        session.add(
            User(
                username="health_admin_mgr",
                email="health_admin_mgr@example.com",
                role=UserRole.ADMIN,
                is_active=True,
            )
        )
        await session.commit()

    manager = DatabaseProvisioningManager(db_manager, settings)
    assert await manager.check_database_health() is True
    await db_manager.close()
