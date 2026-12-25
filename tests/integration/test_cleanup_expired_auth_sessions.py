"""Real PostgreSQL coverage for expired auth session cleanup and reuse detection."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import column, select, table
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
from filomesa.domain.value_objects.identifiers import RefreshTokenFamilyId, UserId
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobResult
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.security.services import AuthSessionTokenSecurityService, RefreshTokenSecurityService
from filomesa.usecase.auth.refresh_token import RefreshTokenUseCase, RefreshTokenUseCaseRequest
from filomesa.usecase.maintenance.cleanup_expired_runtime_records import CleanupExpiredRuntimeRecordsJob

_REFRESH_TOKENS = RefreshTokenDomainService(RefreshTokenSecurityService("cleanup-test-pepper"))
_ACCESS_TOKENS = AuthSessionTokenDomainService(AuthSessionTokenSecurityService("cleanup-test-pepper"))
_REFRESH = table("refresh_sessions", column("id"))
_AUTH = table("auth_sessions", column("id"))


@pytest_asyncio.fixture
async def engine(isolated_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(isolated_database_url)
    yield engine
    await engine.dispose()


def _uow(engine: AsyncEngine) -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(lambda: AsyncSession(engine))


async def _run(engine: AsyncEngine, execution: dict[str, int | None]) -> MaintenanceJobResult:
    job = CleanupExpiredRuntimeRecordsJob(
        uow_factory=lambda: _uow(engine),
        execution_settings_factory=lambda: MaintenanceExecutionSettings.model_validate(
            {"cleanup_expired_runtime_records": execution}
        ),
    )
    return await job.run(MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="auth-test"))


async def _user(engine: AsyncEngine) -> UserId:
    async with _uow(engine) as uow:
        user = await uow.user.create_user(
            username="auth-cleanup-user", email="auth-cleanup@example.com", role=UserRole.USER
        )
        await uow.commit()
    assert user.id is not None
    return user.id


async def _refresh_row(
    engine: AsyncEngine,
    user_id: UserId,
    family: RefreshTokenFamilyId,
    *,
    expires_in_days: int,
    revoked_ago: timedelta | None = None,
) -> tuple[uuid.UUID, str]:
    now = datetime.now(UTC)
    plain_token, token_hash = _REFRESH_TOKENS.create_token_pair()
    row_id = uuid.uuid4()
    async with _uow(engine) as uow:
        await uow.refresh_session.add(
            RefreshSession(
                id=row_id,
                user_id=user_id,
                token_hash=token_hash,
                token_family_id=family,
                expires_at=now + timedelta(days=expires_in_days),
                revoked_at=None if revoked_ago is None else now - revoked_ago,
            )
        )
        await uow.commit()
    return row_id, str(plain_token)


async def _auth_row(
    engine: AsyncEngine, user_id: UserId, family: RefreshTokenFamilyId, *, expires_in_days: int
) -> uuid.UUID:
    _, token_hash = _ACCESS_TOKENS.create_token_pair()
    row_id = uuid.uuid4()
    async with _uow(engine) as uow:
        await uow.auth_session.add(
            AuthSession(
                id=row_id,
                user_id=user_id,
                token_hash=token_hash,
                token_family_id=family,
                expires_at=datetime.now(UTC) + timedelta(days=expires_in_days),
            )
        )
        await uow.commit()
    return row_id


async def _ids(engine: AsyncEngine) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    async with AsyncSession(engine) as session:
        refresh = set((await session.execute(select(_REFRESH.c.id))).scalars().all())
        auth = set((await session.execute(select(_AUTH.c.id))).scalars().all())
    return refresh, auth


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_families_without_any_retained_session_lose_refresh_rows(engine: AsyncEngine) -> None:
    user_id = await _user(engine)
    dead, alive, recent, access_alive, logged_out = (uuid.uuid4() for _ in range(5))
    await _refresh_row(engine, user_id, dead, expires_in_days=-9, revoked_ago=timedelta(days=9))
    await _refresh_row(engine, user_id, dead, expires_in_days=-8)
    await _auth_row(engine, user_id, dead, expires_in_days=-8)
    alive_old, _ = await _refresh_row(engine, user_id, alive, expires_in_days=-8, revoked_ago=timedelta(days=30))
    alive_current, _ = await _refresh_row(engine, user_id, alive, expires_in_days=20)
    await _auth_row(engine, user_id, alive, expires_in_days=-8)
    recent_old, _ = await _refresh_row(engine, user_id, recent, expires_in_days=-8, revoked_ago=timedelta(days=9))
    recent_last, _ = await _refresh_row(engine, user_id, recent, expires_in_days=-6)
    recent_auth = await _auth_row(engine, user_id, recent, expires_in_days=-6)
    outlived, _ = await _refresh_row(engine, user_id, access_alive, expires_in_days=-8)
    live_auth = await _auth_row(engine, user_id, access_alive, expires_in_days=1)
    revoked_unexpired, _ = await _refresh_row(
        engine, user_id, logged_out, expires_in_days=5, revoked_ago=timedelta(days=20)
    )
    before = await _ids(engine)

    unset = await _run(engine, {"auth_session_retention_days": None})

    assert unset.processed_count == 0
    assert await _ids(engine) == before

    result = await _run(engine, {"auth_session_retention_days": 7})

    assert result.processed_count == 4
    assert await _ids(engine) == (
        {alive_old, alive_current, recent_old, recent_last, outlived, revoked_unexpired},
        {recent_auth, live_auth},
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_reusing_an_expired_rotated_token_still_revokes_a_live_family(engine: AsyncEngine) -> None:
    user_id = await _user(engine)
    family = uuid.uuid4()
    _, stolen_token = await _refresh_row(engine, user_id, family, expires_in_days=-8, revoked_ago=timedelta(days=30))
    _, current_token = await _refresh_row(engine, user_id, family, expires_in_days=20)
    await _run(engine, {"auth_session_retention_days": 1})
    refresh = RefreshTokenUseCase(_ACCESS_TOKENS, _REFRESH_TOKENS, _uow(engine), 3600, 86400)

    for token in (stolen_token, current_token):
        with pytest.raises(AppException) as rejected:
            await refresh.execute(RefreshTokenUseCaseRequest(plain_refresh_token=token))
        assert rejected.value.error_code == AuthErrorCode.TOKEN_INVALID
