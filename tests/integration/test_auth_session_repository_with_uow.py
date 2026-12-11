"""Integration tests for auth session repository via UnitOfWork."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.auth.session_management import ListAuthSessionsUseCase, ListAuthSessionsUseCaseRequest


@pytest_asyncio.fixture
async def pg_uow(integration_database_url: str) -> AsyncIterator[SqlAlchemyUnitOfWork]:
    """Provide a SqlAlchemyUnitOfWork backed by PostgreSQL."""
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    uow = SqlAlchemyUnitOfWork(session_factory)
    yield uow
    await engine.dispose()


@pytest_asyncio.fixture
async def isolated_pg_uow(isolated_database_url: str) -> AsyncIterator[SqlAlchemyUnitOfWork]:
    """Provide a UnitOfWork backed by a database isolated to one test."""
    engine = create_async_engine(isolated_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    uow = SqlAlchemyUnitOfWork(session_factory)
    yield uow
    await engine.dispose()


def _hash(seed: int) -> AuthSessionTokenHash:
    return AuthSessionTokenHash.validate(f"{seed:064x}")


@pytest.mark.asyncio
async def test_auth_session_device_info_persists_by_token_family(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    """Device labels should persist independently of rotating auth session rows."""
    family_id = uuid.uuid4()

    async with pg_uow:
        added = await pg_uow.auth_session_device_info.add(
            AuthSessionDeviceInfo(
                token_family_id=family_id, device_label="Chrome on Windows", created_at=datetime.now(UTC)
            )
        )
        assert added.device_label == "Chrome on Windows"
        await pg_uow.commit()

    async with pg_uow:
        records = await pg_uow.auth_session_device_info.list_by_token_family_ids([family_id])

        assert len(records) == 1
        assert records[0].token_family_id == family_id
        assert records[0].device_label == "Chrome on Windows"


@pytest.mark.asyncio
async def test_auth_session_create_lookup_revoke_and_touch(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Auth sessions should support hash lookup, revoke, and explicit last_seen_at updates."""
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    family_id = uuid.uuid4()

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="auth-session-user",
            email="auth-session-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None

        added = await pg_uow.auth_session.add(
            AuthSession(
                id=session_id,
                user_id=user.id,
                token_hash=_hash(1),
                expires_at=now + timedelta(minutes=30),
                refresh_session_id=None,
                token_family_id=family_id,
            )
        )
        older_session_id = uuid.uuid4()
        await pg_uow.auth_session.add(
            AuthSession(
                id=older_session_id,
                user_id=user.id,
                token_hash=_hash(2),
                expires_at=now + timedelta(minutes=30),
                last_seen_at=now,
            )
        )
        assert added.id == session_id
        assert added.created_at is not None
        assert added.last_seen_at is None
        await pg_uow.commit()

    async with pg_uow:
        by_hash = await pg_uow.auth_session.get_by_token_hash(_hash(1))
        assert by_hash is not None
        assert by_hash.id == session_id
        assert by_hash.is_active(now)

        seen_at = now + timedelta(minutes=5)
        assert await pg_uow.auth_session.touch_last_seen(session_id, seen_at) is True
        await pg_uow.commit()

    listed = await ListAuthSessionsUseCase(pg_uow).execute(
        ListAuthSessionsUseCaseRequest(user_id=user.id, current_auth_session_id=session_id)
    )
    assert [item.auth_session_id for item in listed.sessions] == [session_id, older_session_id]
    assert listed.sessions[0].last_seen_at == seen_at

    async with pg_uow:
        assert await pg_uow.auth_session.revoke(session_id, now + timedelta(minutes=6)) is True
        await pg_uow.commit()

    async with pg_uow:
        revoked = await pg_uow.auth_session.get_by_id(session_id)
        assert revoked is not None
        assert revoked.last_seen_at == seen_at
        assert revoked.revoked_at is not None
        assert revoked.is_active(now + timedelta(minutes=7)) is False

        assert await pg_uow.auth_session.revoke(session_id, now + timedelta(minutes=8)) is False
        assert await pg_uow.auth_session.get_by_id(uuid.uuid4()) is None
        assert await pg_uow.auth_session.get_by_token_hash(_hash(99)) is None
        assert await pg_uow.auth_session.touch_last_seen(uuid.uuid4(), now) is False


@pytest.mark.asyncio
async def test_auth_session_list_active_for_user_filters_and_orders_contract_rows(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    """Active session listing must apply owner, expiry, revocation, and stable ordering predicates."""
    now = datetime.now(UTC)
    latest_seen_id = uuid.uuid4()
    tie_newer_id = uuid.uuid4()
    tie_older_id = uuid.uuid4()
    null_seen_id = uuid.uuid4()

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="auth-session-list-user",
            email="auth-session-list-user@example.com",
            role=UserRole.USER,
        )
        other_user = await pg_uow.user.create_user(
            username="auth-session-list-other-user",
            email="auth-session-list-other-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        assert other_user.id is not None

        for session_id, seed, created_at, last_seen_at in (
            (latest_seen_id, 50, now - timedelta(days=3), now + timedelta(hours=1)),
            (tie_newer_id, 51, now - timedelta(days=1), now),
            (tie_older_id, 52, now - timedelta(days=2), now),
            (null_seen_id, 53, now - timedelta(hours=1), None),
        ):
            await pg_uow.auth_session.add(
                AuthSession(
                    id=session_id,
                    user_id=user.id,
                    token_hash=_hash(seed),
                    expires_at=now + timedelta(minutes=30),
                    created_at=created_at,
                    last_seen_at=last_seen_at,
                )
            )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(54),
                expires_at=now,
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(55),
                expires_at=now + timedelta(minutes=30),
                revoked_at=now,
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=other_user.id,
                token_hash=_hash(56),
                expires_at=now + timedelta(minutes=30),
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        active = await pg_uow.auth_session.list_active_for_user(user.id, now)

        assert [session.id for session in active] == [latest_seen_id, tie_newer_id, tie_older_id, null_seen_id]
        assert all(session.user_id == user.id and session.is_active(now) for session in active)


@pytest.mark.asyncio
async def test_auth_session_revoke_all_for_user_and_family(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Logout and refresh-family reuse handling should revoke active auth sessions."""
    now = datetime.now(UTC)
    family_id = uuid.uuid4()

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="auth-session-revoke-user",
            email="auth-session-revoke-user@example.com",
            role=UserRole.USER,
        )
        other_user = await pg_uow.user.create_user(
            username="auth-session-other-user",
            email="auth-session-other-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        assert other_user.id is not None

        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(10),
                expires_at=now + timedelta(minutes=30),
                token_family_id=family_id,
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(11),
                expires_at=now + timedelta(minutes=30),
                token_family_id=uuid.uuid4(),
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=other_user.id,
                token_hash=_hash(12),
                expires_at=now + timedelta(minutes=30),
                token_family_id=family_id,
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        family_revoked = await pg_uow.auth_session.revoke_family(family_id, now)
        assert family_revoked == 2
        await pg_uow.commit()

    async with pg_uow:
        user_revoked = await pg_uow.auth_session.revoke_all_for_user(user.id, now + timedelta(seconds=1))
        assert user_revoked == 1
        await pg_uow.commit()

    async with pg_uow:
        first_session = await pg_uow.auth_session.get_by_token_hash(_hash(10))
        second_session = await pg_uow.auth_session.get_by_token_hash(_hash(11))
        third_session = await pg_uow.auth_session.get_by_token_hash(_hash(12))
        assert first_session is not None
        assert second_session is not None
        assert third_session is not None
        assert first_session.revoked_at is not None
        assert second_session.revoked_at is not None
        assert third_session.revoked_at is not None


@pytest.mark.asyncio
async def test_auth_session_bulk_revoke_only_loads_active_rows(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Family/user revoke should ignore already revoked rows before loading models."""
    now = datetime.now(UTC)
    family_id = uuid.uuid4()
    already_revoked_at = now - timedelta(minutes=1)

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="auth-session-active-filter-user",
            email="auth-session-active-filter-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(40),
                expires_at=now + timedelta(minutes=30),
                token_family_id=family_id,
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(41),
                expires_at=now + timedelta(minutes=30),
                revoked_at=already_revoked_at,
                token_family_id=family_id,
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(42),
                expires_at=now + timedelta(minutes=30),
                token_family_id=uuid.uuid4(),
            )
        )
        await pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(43),
                expires_at=now + timedelta(minutes=30),
                revoked_at=already_revoked_at,
                token_family_id=uuid.uuid4(),
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        assert await pg_uow.auth_session.revoke_family(family_id, now) == 1
        assert await pg_uow.auth_session.revoke_all_for_user(user.id, now + timedelta(seconds=1)) == 1
        await pg_uow.commit()

    async with pg_uow:
        family_pre_revoked = await pg_uow.auth_session.get_by_token_hash(_hash(41))
        user_pre_revoked = await pg_uow.auth_session.get_by_token_hash(_hash(43))
        assert family_pre_revoked is not None
        assert user_pre_revoked is not None
        assert family_pre_revoked.revoked_at == already_revoked_at
        assert user_pre_revoked.revoked_at == already_revoked_at


@pytest.mark.asyncio
async def test_auth_session_in_memory_consistency_after_revoke_and_touch(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Revoke and touch_last_seen must update in-memory state within the same UoW transaction.

    Regression: the earlier synchronize_session=False bulk-update approach left stale
    attribute values in SQLAlchemy's identity map, causing potential misreads when the
    same session object was accessed again in the same AsyncSession before commit.
    """
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    seen_at = now + timedelta(minutes=3)
    revoked_at = now + timedelta(minutes=4)

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="auth-session-inmem-user",
            email="auth-session-inmem-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        await pg_uow.auth_session.add(
            AuthSession(
                id=session_id,
                user_id=user.id,
                token_hash=_hash(30),
                expires_at=now + timedelta(minutes=30),
            )
        )
        await pg_uow.commit()

    # touch and revoke within the same UoW, then verify via get_by_id in the same transaction
    async with pg_uow:
        assert await pg_uow.auth_session.touch_last_seen(session_id, seen_at) is True
        assert await pg_uow.auth_session.revoke(session_id, revoked_at) is True

        # get_by_id re-uses the same AsyncSession; must reflect the updated values
        fetched = await pg_uow.auth_session.get_by_id(session_id)
        assert fetched is not None
        assert fetched.last_seen_at == seen_at, "last_seen_at must be updated in-memory after touch_last_seen"
        assert fetched.revoked_at == revoked_at, "revoked_at must be updated in-memory after revoke"


@pytest.mark.asyncio
async def test_auth_session_cleanup_candidates_and_unique_token_hash(
    isolated_pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    """Cleanup queries should find expired/revoked rows and token_hash should be unique."""
    now = datetime.now(UTC)

    async with isolated_pg_uow:
        user = await isolated_pg_uow.user.create_user(
            username="auth-session-cleanup-user",
            email="auth-session-cleanup-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None

        await isolated_pg_uow.auth_session.add(
            AuthSession(user_id=user.id, token_hash=_hash(20), expires_at=now - timedelta(minutes=1))
        )
        await isolated_pg_uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=_hash(21),
                expires_at=now + timedelta(minutes=30),
                revoked_at=now,
            )
        )
        await isolated_pg_uow.auth_session.add(
            AuthSession(user_id=user.id, token_hash=_hash(22), expires_at=now + timedelta(minutes=30))
        )
        await isolated_pg_uow.commit()

    async with isolated_pg_uow:
        with pytest.raises(IntegrityError):
            await isolated_pg_uow.auth_session.add(
                AuthSession(user_id=user.id, token_hash=_hash(22), expires_at=now + timedelta(minutes=30))
            )
            await isolated_pg_uow.commit()
