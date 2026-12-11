"""Database-specific provisioning backend implementations."""

from __future__ import annotations

import logging

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, func, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.database.capability_role_provisioning import (
    admin_database_url,
    provision_capability_roles,
)
from filomesa.infrastructure.database.config_models import InstallationStateModel
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.current_artifacts import (
    activate_runtime_write_epoch,
    install_current_database_artifacts,
)
from filomesa.infrastructure.database.migrations import (
    DatabaseMigrationState,
    check_database_migration_head,
    public_database_is_empty,
    stamp_database_head,
)
from filomesa.infrastructure.database.models import SystemConfig
from filomesa.infrastructure.database.runtime_write_contract import runtime_write_epoch_from_token
from filomesa.infrastructure.database.schema_verification import SchemaDrift, verify_schema
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

logger = logging.getLogger(__name__)


class InitializedDatabase(BaseModel):
    """Database location prepared by a provisioning backend."""

    model_config = ConfigDict(frozen=True)

    url: str


class PostgreSQLProvisioningBackend:
    """PostgreSQL provisioning backend."""

    def __init__(self, db_manager: DatabaseManager, settings: Settings):
        self.db_manager = db_manager
        self.settings = settings

    @classmethod
    def supports(cls, database_url: str) -> bool:
        """Return True for PostgreSQL URLs."""
        return database_url.startswith(("postgresql://", "postgresql+"))

    def database_exists(self) -> bool:
        """Defer PostgreSQL freshness checks to the async initialization path.

        PostgreSQL databases are provisioned externally (compose, Cloud SQL, RDS, etc.),
        so this synchronous API does not own an existence check. `initialize_database`
        inspects the public schema over its async connection and rejects every non-empty
        database before creating current tables or artifacts.
        """
        return False

    async def is_database_empty(self) -> bool:
        """Check whether PostgreSQL has no tables in its public schema."""
        return await _database_is_empty(self.db_manager)

    async def initialize_database(self) -> InitializedDatabase | None:
        """Create PostgreSQL tables, seed default configuration, and stamp the current head."""
        try:
            logger.info("Initializing database using PostgreSQL backend")
            is_empty = await _database_is_empty(self.db_manager)
            if not is_empty:
                logger.error(
                    "Fresh database initialization requires an empty public schema. Existing schema and data were "
                    "left unchanged; verify the database or use a reviewed migration/cutover procedure. Recreate "
                    "only disposable databases after confirming their data may be discarded."
                )
                return None
            await provision_capability_roles(admin_database_url(self.db_manager.database_url))
            await self.db_manager.create_tables()
            await self.install_current_artifacts()
            await _seed_default_config(self.db_manager, self.settings)
            await self._seed_initial_installation_state()

            def session_factory() -> AsyncSession:
                return AsyncSession(self.db_manager.engine)

            async with SqlAlchemyUnitOfWork(session_factory) as uow:
                await uow.run_sync(_verify_fresh_database_ready_for_stamp)
                await uow.run_sync(stamp_database_head)
                await uow.commit()

            logger.info("Database tables created and current head stamped successfully")
            return InitializedDatabase(url=self.db_manager.database_url)

        except Exception as exc:
            logger.error(f"Database initialization failed: {exc}")
            return None

    async def finalize_database(self, initialized_database: InitializedDatabase) -> bool:
        """Verify the active admin prerequisite, then complete the pending installation."""
        if initialized_database.url != self.db_manager.database_url:
            logger.error("Database finalization target does not match the initialized database")
            return False
        try:

            def session_factory() -> AsyncSession:
                return AsyncSession(self.db_manager.engine)

            async with SqlAlchemyUnitOfWork(session_factory) as uow:
                await uow.run_sync(_verify_admin_ready_for_completion)
                if not await uow.installation.complete(expected_status=InstallationStatus.PENDING):
                    raise AppException(
                        DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                        "Fresh database installation state was not pending",
                    )
                await uow.commit()
            logger.info("Database initialization completed successfully")
            return True
        except Exception as exc:
            logger.error("Database finalization failed before installation completion: %s", exc)
            return False

    async def check_database_health(self) -> bool:
        """Verify basic connectivity and the presence of an active admin user."""
        return await _check_database_health(self.db_manager)

    async def check_database_connection(self) -> bool:
        """Verify runtime database connectivity without exposing driver errors."""
        return await _check_database_connection(self.db_manager)

    async def check_active_admin_user(self) -> bool:
        """Verify the active admin prerequisite without collapsing query errors."""
        return await _ensure_admin_user_exists(self.db_manager)

    async def check_installation_state(self) -> InstallationState | None:
        """Read the persisted installation state through the UoW repository."""

        def session_factory() -> AsyncSession:
            return AsyncSession(self.db_manager.engine)

        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            state = await uow.installation.get()
            await uow.commit()
            return state

    async def check_schema(self) -> SchemaDrift:
        """Return schema differences between the live DB and SQLModel metadata."""
        async with self.db_manager.engine.begin() as async_conn:
            return await async_conn.run_sync(verify_schema)

    async def check_migration_head(self) -> DatabaseMigrationState:
        """Return the read-only Alembic head comparison."""
        return await check_database_migration_head(self.db_manager)

    async def install_current_artifacts(self) -> None:
        """Install SQLModel-external objects for the current database shape."""
        async with self.db_manager.engine.begin() as async_conn:
            await async_conn.run_sync(install_current_database_artifacts)

    async def _seed_initial_installation_state(self) -> None:
        """Persist the first active epoch and PENDING installation state."""
        epoch = runtime_write_epoch_from_token(
            token=self.settings.runtime_write.epoch_token,
            release_identity="db-provision",
            release_generation=1,
        )
        async with self.db_manager.engine.begin() as connection:
            await connection.run_sync(
                lambda sync_connection: activate_runtime_write_epoch(
                    sync_connection,
                    epoch=epoch,
                    expected_active_epoch_id=None,
                )
            )
            await connection.execute(
                insert(InstallationStateModel).values(
                    id=1,
                    status=InstallationStatus.PENDING,
                    completed_at=None,
                    created_at=func.now(),
                )
            )


async def _seed_default_config(db_manager: DatabaseManager, settings: Settings) -> None:
    """Store the default system config when the singleton row is missing."""
    from filomesa.domain.value_objects.system_config import LLMProviderSettings
    from filomesa.domain.value_objects.system_config import SystemConfig as SystemConfigEntity
    from filomesa.infrastructure.config.serialization import dump_json_with_secrets

    async with AsyncSession(db_manager.engine) as session:
        existing_config = await session.get(SystemConfig, 1)
        if existing_config is not None:
            return

        default_config = SystemConfigEntity(
            llm_provider=LLMProviderSettings(
                provider_type=settings.llm_provider.provider_type,
                base_url=settings.llm_provider.base_url,
                api_key=settings.llm_provider.api_key,
                timeout_seconds=settings.llm_provider.timeout_seconds,
                model_management_url=settings.llm_provider.model_management_url,
            ),
        )
        system_config = SystemConfig(id=1, config_json=dump_json_with_secrets(default_config))
        session.add(system_config)
        await session.commit()
        logger.info("Stored default system configuration")


def _verify_fresh_database_ready_for_stamp(connection: Connection) -> None:
    """Require current shape, one active epoch, and pending state before stamping the head.

    Admin existence is deliberately not required here: fresh provisioning must reach a
    versioned current head without an administrator, per the adminless `db provision` contract.
    """
    drift = verify_schema(connection)
    if drift.has_drift:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            f"Fresh database schema verification failed: {drift.model_dump()}",
        )
    active_epoch_count = connection.scalar(text("SELECT count(*) FROM runtime_write_epochs WHERE active"))
    if active_epoch_count != 1:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "Fresh database requires exactly one active runtime-write epoch",
        )
    has_pending_installation = connection.scalar(
        text("SELECT EXISTS (SELECT 1 FROM installation_state WHERE id = 1 AND status = 'PENDING')")
    )
    if has_pending_installation is not True:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            "Fresh database requires a pending installation state",
        )


def _verify_admin_ready_for_completion(connection: Connection) -> None:
    """Require an active admin before completing the pending installation."""
    has_active_admin = connection.scalar(text("SELECT EXISTS (SELECT 1 FROM users WHERE role = 'ADMIN' AND is_active)"))
    if has_active_admin is not True:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "Fresh database requires an active admin user",
        )


async def _database_is_empty(db_manager: DatabaseManager) -> bool:
    async with db_manager.engine.connect() as connection:
        return await connection.run_sync(public_database_is_empty)


async def _check_database_health(db_manager: DatabaseManager) -> bool:
    """Verify basic connectivity and the presence of an active admin user."""
    try:
        return await _ensure_admin_user_exists(db_manager)
    except Exception:
        logger.error("Database health check failed")
        return False


async def _check_database_connection(db_manager: DatabaseManager) -> bool:
    """Return whether the runtime database accepts a basic read-only query."""
    try:
        async with db_manager.engine.connect() as connection:
            await connection.execute(select(1))
    except Exception:
        logger.error("Database connection check failed")
        return False
    return True


async def _ensure_admin_user_exists(db_manager: DatabaseManager) -> bool:
    """Return True when at least one active admin user exists."""
    from sqlmodel import select

    from filomesa.infrastructure.database.models import User, UserRole

    async with AsyncSession(db_manager.engine) as session:
        result = await session.execute(select(User).where(User.role == UserRole.ADMIN, User.is_active).limit(1))
        if result.scalars().first() is None:
            logger.error("Health check failed: no active admin user found")
            return False
        return True
