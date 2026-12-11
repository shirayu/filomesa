"""Database initialization and verification facade."""

from __future__ import annotations

from typing import Protocol

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.installation import InstallationState
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.migrations import DatabaseMigrationState
from filomesa.infrastructure.database.provisioning_backends import (
    InitializedDatabase,
    PostgreSQLProvisioningBackend,
)
from filomesa.infrastructure.database.schema_verification import SchemaDrift

__all__ = [
    "InitializedDatabase",
    "ProvisioningBackend",
    "DatabaseProvisioningManager",
    "PostgreSQLProvisioningBackend",
    "create_database_provisioning_manager",
]


class ProvisioningBackend(Protocol):
    """Protocol for database provisioning backends."""

    def __init__(self, db_manager: DatabaseManager, settings: Settings) -> None: ...  # pragma: no cover

    @classmethod
    def supports(cls, database_url: str) -> bool: ...  # pragma: no cover

    def database_exists(self) -> bool: ...  # pragma: no cover

    async def is_database_empty(self) -> bool: ...  # pragma: no cover

    async def initialize_database(self) -> InitializedDatabase | None: ...  # pragma: no cover

    async def finalize_database(self, initialized_database: InitializedDatabase) -> bool: ...  # pragma: no cover

    async def check_database_health(self) -> bool: ...  # pragma: no cover

    async def check_database_connection(self) -> bool: ...  # pragma: no cover

    async def check_active_admin_user(self) -> bool: ...  # pragma: no cover

    async def check_installation_state(self) -> InstallationState | None: ...  # pragma: no cover

    async def check_schema(self) -> SchemaDrift: ...  # pragma: no cover

    async def check_migration_head(self) -> DatabaseMigrationState: ...  # pragma: no cover


class DatabaseProvisioningManager:
    """Facade that delegates database provisioning and verification operations."""

    def __init__(self, db_manager: DatabaseManager, settings: Settings):
        self._backend = self._select_backend(db_manager, settings)

    def _select_backend(self, db_manager: DatabaseManager, settings: Settings) -> ProvisioningBackend:
        database_url = settings.database.url
        for backend_cls in _REGISTERED_BACKENDS:
            if backend_cls.supports(database_url):
                return backend_cls(db_manager, settings)
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            f"No database provisioning backend registered for URL: {database_url}",
        )

    def database_exists(self) -> bool:
        return self._backend.database_exists()

    async def is_database_empty(self) -> bool:
        return await self._backend.is_database_empty()

    async def initialize_database(self) -> InitializedDatabase | None:
        return await self._backend.initialize_database()

    async def finalize_database(self, initialized_database: InitializedDatabase) -> bool:
        return await self._backend.finalize_database(initialized_database)

    async def check_database_health(self) -> bool:
        return await self._backend.check_database_health()

    async def check_database_connection(self) -> bool:
        return await self._backend.check_database_connection()

    async def check_active_admin_user(self) -> bool:
        return await self._backend.check_active_admin_user()

    async def check_installation_state(self) -> InstallationState | None:
        return await self._backend.check_installation_state()

    async def check_schema(self) -> SchemaDrift:
        return await self._backend.check_schema()

    async def check_migration_head(self) -> DatabaseMigrationState:
        return await self._backend.check_migration_head()


_REGISTERED_BACKENDS: tuple[type[PostgreSQLProvisioningBackend], ...] = (PostgreSQLProvisioningBackend,)


def create_database_provisioning_manager(
    db_manager: DatabaseManager, settings: Settings
) -> DatabaseProvisioningManager:
    """Create a database provisioning manager instance."""
    return DatabaseProvisioningManager(db_manager, settings)
