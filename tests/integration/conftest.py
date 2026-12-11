"""Shared fixtures for integration tests."""

from __future__ import annotations

import os
import re
import uuid as _uuid
from collections.abc import AsyncGenerator
from datetime import datetime as _datetime
from typing import Protocol

import asyncpg
import pytest
import pytest_asyncio
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.entities.chat_message import ChatMessage as _DomainChatMessage
from filomesa.domain.value_objects.chat_session import ChatSession as _DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata as _ChatSessionMetadata
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot as _GenerationRequestSnapshot,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationResult as _GenerationResult,
)
from filomesa.domain.value_objects.generation_record import (
    TokenUsage as _TokenUsage,
)
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    TokenCount,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole as _DomainMessageRole
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.provisioning import DatabaseProvisioningManager
from filomesa.infrastructure.database.provisioning_backends import InitializedDatabase
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from tests.database_bootstrap_urls import select_test_database_provisioning_url
from tests.database_role_provisioning import (
    create_database_login,
    drop_database_login,
    provision_test_capability_roles,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.runtime_write_epoch_seeding import seed_runtime_write_epoch
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN, make_test_settings
from tests.unit.stubs.message_factory import make_text_message as _make_text_message


class _DatabaseInitializer(Protocol):
    async def initialize_database(self) -> InitializedDatabase | None: ...  # pragma: no cover
    async def finalize_database(self, initialized_database: InitializedDatabase) -> bool: ...  # pragma: no cover


DEFAULT_POSTGRES_TEST_URL = "postgresql+asyncpg://filomesa:password@localhost:25432/filomesa"
POSTGRES_TEST_URL_ENV = "FILOMESA_TEST_DATABASE_URL"


class DatabaseIdentityTestCredentials(BaseModel):
    """Isolated login principals bound to the production capability roles."""

    model_config = ConfigDict(frozen=True)

    runtime_login: str
    runtime_password: SecretStr
    operator_login: str
    operator_password: SecretStr

    def runtime_url(self, database_url: str) -> str:
        """Build a URL for the runtime-only test login."""
        return (
            make_url(database_url)
            .set(
                username=self.runtime_login,
                password=self.runtime_password.get_secret_value(),
            )
            .render_as_string(hide_password=False)
        )

    def operator_url(self, database_url: str) -> str:
        """Build a URL for the operator-only test login."""
        return (
            make_url(database_url)
            .set(
                username=self.operator_login,
                password=self.operator_password.get_secret_value(),
            )
            .render_as_string(hide_password=False)
        )


def build_settings(database_url: str) -> Settings:
    return make_test_settings(database_url, host="127.0.0.1", port=8100)


def create_database_provisioning_manager(database_url: str) -> tuple[DatabaseProvisioningManager, Settings]:
    settings = build_settings(database_url)
    db_manager = DatabaseManager(settings.database.url)
    return DatabaseProvisioningManager(db_manager, settings), settings


async def initialize_and_finalize_backend_db(backend: _DatabaseInitializer) -> None:
    initialized_database = await backend.initialize_database()
    if initialized_database is None:
        pytest.fail("initialize_database should have returned a database location")
    db_manager = DatabaseManager(initialized_database.url)
    async with AsyncSession(db_manager.engine) as session:
        from filomesa.infrastructure.database.models import User, UserRole

        session.add(
            User(
                username=f"fixture_admin_{_uuid.uuid4().hex[:12]}",
                email=None,
                role=UserRole.ADMIN,
                is_active=True,
            )
        )
        await session.commit()
    await _seed_test_runtime_epoch(db_manager)
    await db_manager.close()
    finalized = await backend.finalize_database(initialized_database)
    if not finalized:
        pytest.fail("finalize_database unexpectedly failed")


def _base_postgres_url() -> str:
    return select_test_database_provisioning_url(
        env=os.environ,
        explicit_env=POSTGRES_TEST_URL_ENV,
        default_url=DEFAULT_POSTGRES_TEST_URL,
    )


def _normalize_worker_name(worker_name: str) -> str:
    # regex: justified - replaces characters outside [a-z0-9_] with underscores to build a safe per-worker database name
    normalized = re.sub(r"[^a-z0-9_]", "_", worker_name.lower())
    return normalized or "master"


def _database_url_for_name(base_url: str, database_name: str) -> str:
    return make_url(base_url).set(database=database_name).render_as_string(hide_password=False)


def _admin_database_url(base_url: str) -> str:
    return _database_url_for_name(base_url, "postgres")


def _asyncpg_url(sqlalchemy_url: str) -> str:
    url = make_url(sqlalchemy_url)
    driverless = url.set(drivername="postgresql")
    return driverless.render_as_string(hide_password=False)


async def _create_postgres_database(admin_url: str, database_name: str) -> None:
    conn = await asyncpg.connect(_asyncpg_url(admin_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_name = '"' + database_name.replace('"', '""') + '"'
        await conn.execute(f"DROP DATABASE IF EXISTS {quoted_name} WITH (FORCE)")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
        await conn.execute(f"CREATE DATABASE {quoted_name}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def _drop_postgres_database(admin_url: str, database_name: str) -> None:
    conn = await asyncpg.connect(_asyncpg_url(admin_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_name = '"' + database_name.replace('"', '""') + '"'
        await conn.execute(f"DROP DATABASE IF EXISTS {quoted_name} WITH (FORCE)")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


_provision_test_capability_roles = provision_test_capability_roles
_create_database_login = create_database_login
_drop_database_login = drop_database_login


async def _seed_test_runtime_epoch(db_manager: DatabaseManager) -> None:
    await seed_runtime_write_epoch(db_manager, TEST_RUNTIME_WRITE_TOKEN)


@pytest.fixture(scope="session")
# lint: primitive-type-exempt - pytest xdist worker isolation key
def postgres_test_database_name(worker_id: str) -> str:
    run_token = os.environ.get("PYTEST_XDIST_TESTRUNUID") or _uuid.uuid4().hex[:12]
    name = f"filomesa_test_{run_token}_{_normalize_worker_name(worker_id)}"
    return name[:63]


@pytest_asyncio.fixture(scope="session")
async def postgres_test_database_url(postgres_test_database_name: str) -> AsyncGenerator[str]:
    base_url = _base_postgres_url()
    admin_url = _admin_database_url(base_url)
    test_database_url = _database_url_for_name(base_url, postgres_test_database_name)

    await _provision_test_capability_roles(admin_url)
    await _create_postgres_database(admin_url, postgres_test_database_name)
    db_manager = DatabaseManager(test_database_url)
    settings = build_settings(test_database_url)
    manager = DatabaseProvisioningManager(db_manager, settings)
    try:
        await initialize_and_finalize_backend_db(manager)
        yield test_database_url
    finally:
        await db_manager.close()
        await _drop_postgres_database(admin_url, postgres_test_database_name)


@pytest_asyncio.fixture(scope="session")
async def database_identity_test_credentials(
    postgres_test_database_url: str,
) -> AsyncGenerator[DatabaseIdentityTestCredentials]:
    """Provision disjoint runtime/operator logins without sharing their credentials."""
    admin_url = _admin_database_url(postgres_test_database_url)
    identity = _uuid.uuid4().hex[:12]
    credentials = DatabaseIdentityTestCredentials(
        runtime_login=f"test_runtime_{identity}",
        runtime_password=SecretStr(f"runtime_{_uuid.uuid4().hex}"),
        operator_login=f"test_operator_{identity}",
        operator_password=SecretStr(f"operator_{_uuid.uuid4().hex}"),
    )
    await _create_database_login(
        admin_url,
        login=credentials.runtime_login,
        password=credentials.runtime_password.get_secret_value(),
        capability_role="filomesa_runtime",
    )
    await _create_database_login(
        admin_url,
        login=credentials.operator_login,
        password=credentials.operator_password.get_secret_value(),
        capability_role="filomesa_operator",
    )
    try:
        yield credentials
    finally:
        await _drop_database_login(admin_url, login=credentials.runtime_login)
        await _drop_database_login(admin_url, login=credentials.operator_login)


@pytest_asyncio.fixture
# lint: primitive-type-exempt - pytest xdist worker isolation key
async def empty_database_url(worker_id: str) -> AsyncGenerator[str]:
    """Provide a schema-only PostgreSQL DB (no seeded data) for tests that need an empty state."""
    base_url = _base_postgres_url()
    admin_url = _admin_database_url(base_url)
    run_token = _uuid.uuid4().hex[:12]
    name = f"filomesa_empty_{run_token}_{_normalize_worker_name(worker_id)}"[:63]
    test_url = _database_url_for_name(base_url, name)

    await _provision_test_capability_roles(admin_url)
    await _create_postgres_database(admin_url, name)
    db_manager = DatabaseManager(test_url)
    try:
        await db_manager.create_tables()
        yield test_url
    finally:
        await db_manager.close()
        await _drop_postgres_database(admin_url, name)


@pytest_asyncio.fixture
# lint: primitive-type-exempt - pytest xdist worker isolation key
async def uninitialized_database_url(worker_id: str) -> AsyncGenerator[str]:
    """Provide a PostgreSQL DB with no application tables or artifacts."""
    base_url = _base_postgres_url()
    admin_url = _admin_database_url(base_url)
    run_token = _uuid.uuid4().hex[:12]
    name = f"filomesa_fresh_{run_token}_{_normalize_worker_name(worker_id)}"[:63]
    test_url = _database_url_for_name(base_url, name)

    await _provision_test_capability_roles(admin_url)
    await _create_postgres_database(admin_url, name)
    try:
        yield test_url
    finally:
        await _drop_postgres_database(admin_url, name)


@pytest_asyncio.fixture
async def isolated_database_url(uninitialized_database_url: str) -> AsyncGenerator[str]:
    """Provide a fully initialized database isolated to one test."""
    settings = build_settings(uninitialized_database_url)
    db_manager = DatabaseManager(uninitialized_database_url)
    manager = DatabaseProvisioningManager(db_manager, settings)
    try:
        await initialize_and_finalize_backend_db(manager)
        yield uninitialized_database_url
    finally:
        await db_manager.close()


@pytest_asyncio.fixture
async def pending_setup_database_url(uninitialized_database_url: str) -> AsyncGenerator[str]:
    """Provide a database provisioned but left PENDING, with no admin and no claim."""
    settings = build_settings(uninitialized_database_url)
    db_manager = DatabaseManager(uninitialized_database_url)
    manager = DatabaseProvisioningManager(db_manager, settings)
    try:
        initialized = await manager.initialize_database()
        if initialized is None:
            pytest.fail("initialize_database should have returned a database location")
        yield uninitialized_database_url
    finally:
        await db_manager.close()


@pytest_asyncio.fixture
async def isolated_runtime_database_url(isolated_database_url: str) -> AsyncGenerator[str]:
    """Provide `isolated_database_url` bound to a dedicated runtime-only login.

    Production application processes (including the mandatory startup
    recovery sweep) always connect through the `filomesa_runtime` capability
    role, never through the database owner/admin login used for migrations.
    Tests that boot the full application through the production lifespan
    need a connection URL that can actually pass that role binding check.
    """
    admin_url = _admin_database_url(_base_postgres_url())
    identity = _uuid.uuid4().hex[:12]
    runtime_login = f"test_iso_runtime_{identity}"
    runtime_password = f"runtime_{_uuid.uuid4().hex}"
    await _create_database_login(
        admin_url,
        login=runtime_login,
        password=runtime_password,
        capability_role="filomesa_runtime",
    )
    try:
        yield (
            make_url(isolated_database_url)
            .set(username=runtime_login, password=runtime_password)
            .render_as_string(hide_password=False)
        )
    finally:
        await _drop_database_login(admin_url, login=runtime_login)


@pytest.fixture
def integration_database_url(
    postgres_test_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> str:
    return database_identity_test_credentials.runtime_url(postgres_test_database_url)


@pytest.fixture
def operator_database_url(
    postgres_test_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> str:
    return database_identity_test_credentials.operator_url(postgres_test_database_url)


@pytest.fixture
def integration_settings(integration_database_url: str) -> Settings:
    return build_settings(integration_database_url)


@pytest_asyncio.fixture
async def db_user(db_session: AsyncSession):
    """Insert a User row and return it so tests can satisfy FK constraints."""
    from filomesa.infrastructure.database.models import User, UserRole

    user = User(
        id=_uuid.uuid4(),
        username="test_user",
        email="test_user@example.com",
        role=UserRole.USER,
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest_asyncio.fixture
async def db_session(integration_database_url: str) -> AsyncGenerator[AsyncSession]:
    engine = create_async_engine(integration_database_url, echo=False)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        await connection.execute(
            text("SELECT set_config('app.runtime_write_epoch_token', :epoch_token, true)"),
            {"epoch_token": TEST_RUNTIME_WRITE_TOKEN},
        )
        async with AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session
        await transaction.rollback()
    await engine.dispose()


# ---------------------------------------------------------------------------
# Builder helpers shared between repository-level tests
# ---------------------------------------------------------------------------


async def create_test_user(db_session: AsyncSession, user_id: UserId | None = None) -> UserId:
    """Insert a minimal User row and return its id."""
    from filomesa.infrastructure.database.models import User, UserRole

    uid = user_id or _uuid.uuid4()
    user = User(
        id=uid,
        username=f"testuser_{uid.hex[:8]}",
        email=f"test_{uid.hex[:8]}@example.com",
        role=UserRole.USER,
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    return uid


def build_test_session(
    session_id: SessionId,
    user_id: UserId,
    *,
    title: str,
    created_at: _datetime,
    last_activity: _datetime,
) -> _DomainChatSession:
    return _DomainChatSession(
        id=session_id,
        user_id=user_id,
        title=title,
        created_at=created_at,
        last_activity=last_activity,
        metadata=_ChatSessionMetadata(message_count=0, models_used=None),
    )


def build_test_message(
    message_id: MessageId,
    session_id: SessionId,
    user_id: UserId,
    *,
    role: _DomainMessageRole,
    content: str,
    created_at: _datetime,
    model: str | None = None,
    total_tokens: TokenCount | None = None,
) -> _DomainChatMessage:
    msg = _make_text_message(role, content, message_id=message_id, session_id=session_id, user_id=user_id)
    msg.created_at = created_at
    if model is not None:
        msg.generation_request = _GenerationRequestSnapshot(model=model)
    if total_tokens is not None:
        msg.generation_result = _GenerationResult(token_usage=_TokenUsage(total_tokens=total_tokens))
    return msg


@pytest_asyncio.fixture
async def pg_uow(integration_database_url: str) -> AsyncGenerator[SqlAlchemyUnitOfWork]:
    """Provide a runtime-write UnitOfWork backed by PostgreSQL."""
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    uow = create_runtime_write_uow(session_factory)
    yield uow
    await engine.dispose()
