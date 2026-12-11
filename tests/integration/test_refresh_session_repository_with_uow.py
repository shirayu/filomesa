"""Integration tests for refresh session repository via UnitOfWork."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlmodel import select

from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import RefreshSession as RefreshSessionModel
from filomesa.infrastructure.database.repositories.refresh_session import RefreshSessionRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


@pytest_asyncio.fixture
async def pg_uow(integration_database_url: str) -> AsyncIterator[SqlAlchemyUnitOfWork]:
    """Provide a SqlAlchemyUnitOfWork backed by PostgreSQL."""
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    uow = SqlAlchemyUnitOfWork(session_factory)
    yield uow
    await engine.dispose()


def _hash(seed: int) -> RefreshTokenHash:
    return RefreshTokenHash.validate(f"{seed:064x}")


@pytest.mark.asyncio
async def test_refresh_session_rotation_and_family_revocation(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Refresh sessions should support atomic rotation shape and family-wide revocation."""
    user_id = uuid.uuid4()
    family_id = uuid.uuid4()
    now = datetime.now(UTC)
    first_id = uuid.uuid4()
    second_id = uuid.uuid4()
    third_id = uuid.uuid4()

    async with pg_uow:
        await pg_uow.user.create_user(
            username="refresh-user",
            email="refresh-user@example.com",
            role=UserRole.USER,
        )
        created_user = await pg_uow.user.get_user_by_username("refresh-user")
        assert created_user is not None
        assert created_user.id is not None
        user_id = created_user.id

        first = await pg_uow.refresh_session.add(
            RefreshSession(
                id=first_id,
                user_id=user_id,
                token_hash=_hash(1),
                token_family_id=family_id,
                expires_at=now + timedelta(days=30),
            )
        )
        assert first.created_at is not None

        assert await pg_uow.refresh_session.revoke(first_id, now) is True
        second = await pg_uow.refresh_session.add(
            RefreshSession(
                id=second_id,
                user_id=user_id,
                token_hash=_hash(2),
                token_family_id=family_id,
                expires_at=now + timedelta(days=30),
                rotated_from_id=first_id,
            )
        )
        assert second.rotated_from_id == first_id

        assert await pg_uow.refresh_session.revoke(second_id, now + timedelta(seconds=1)) is True
        await pg_uow.refresh_session.add(
            RefreshSession(
                id=third_id,
                user_id=user_id,
                token_hash=_hash(3),
                token_family_id=family_id,
                expires_at=now + timedelta(days=30),
                rotated_from_id=second_id,
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        by_hash = await pg_uow.refresh_session.get_by_token_hash(_hash(2))
        assert by_hash is not None
        assert by_hash.id == second_id
        assert by_hash.is_revoked()

        revoked_count = await pg_uow.refresh_session.revoke_family(family_id, now + timedelta(seconds=2))
        assert revoked_count == 1
        await pg_uow.commit()

    async with pg_uow:
        family = [await pg_uow.refresh_session.get_by_token_hash(_hash(token_id)) for token_id in (1, 2, 3)]
        assert {session.id for session in family if session is not None} == {first_id, second_id, third_id}
        assert all(session is not None and session.revoked_at is not None for session in family)


@pytest.mark.asyncio
async def test_refresh_session_revoke_all_for_user(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Logout support should revoke all active refresh sessions for one user."""
    now = datetime.now(UTC)

    async with pg_uow:
        created_user = await pg_uow.user.create_user(
            username="logout-user",
            email="logout-user@example.com",
            role=UserRole.USER,
        )
        other_user = await pg_uow.user.create_user(
            username="other-user",
            email="other-user@example.com",
            role=UserRole.USER,
        )
        assert created_user.id is not None
        assert other_user.id is not None

        await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=created_user.id,
                token_hash=_hash(10),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=created_user.id,
                token_hash=_hash(11),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=other_user.id,
                token_hash=_hash(12),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        revoked = await pg_uow.refresh_session.revoke_all_for_user(created_user.id, now)
        assert revoked == 2
        await pg_uow.commit()

    async with pg_uow:
        first_session = await pg_uow.refresh_session.get_by_token_hash(_hash(10))
        second_session = await pg_uow.refresh_session.get_by_token_hash(_hash(11))
        assert first_session is not None
        assert second_session is not None
        assert first_session.revoked_at is not None
        assert second_session.revoked_at is not None

        other_session = await pg_uow.refresh_session.get_by_token_hash(_hash(12))
        assert other_session is not None
        assert other_session.revoked_at is None


@pytest.mark.asyncio
async def test_refresh_session_get_by_id_returns_session(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """get_by_id should return the persisted session when the ID exists."""
    now = datetime.now(UTC)

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="getbyid-user",
            email="getbyid-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None

        added = await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=user.id,
                token_hash=_hash(30),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        assert added.id is not None
        await pg_uow.commit()

    async with pg_uow:
        found = await pg_uow.refresh_session.get_by_id(added.id)
        assert found is not None
        assert found.id == added.id

        missing = await pg_uow.refresh_session.get_by_id(uuid.uuid4())
        assert missing is None


@pytest.mark.asyncio
async def test_refresh_session_get_by_token_hash_returns_none_when_missing(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    """get_by_token_hash should return None when no matching session exists."""
    async with pg_uow:
        result = await pg_uow.refresh_session.get_by_token_hash(_hash(99))
        assert result is None


@pytest.mark.asyncio
async def test_refresh_session_revoke_already_revoked_returns_false(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """revoke() should return False when the session is already revoked."""
    now = datetime.now(UTC)

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="already-revoked-user",
            email="already-revoked-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None

        session = await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=user.id,
                token_hash=_hash(40),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        assert session.id is not None
        first = await pg_uow.refresh_session.revoke(session.id, now)
        assert first is True
        second = await pg_uow.refresh_session.revoke(session.id, now)
        assert second is False
        await pg_uow.commit()


@pytest.mark.asyncio
async def test_refresh_session_revoke_uses_database_state_when_model_is_stale(
    integration_database_url: str,
) -> None:
    """revoke() should not trust a stale model already loaded in the same SQLAlchemy session."""
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    now = datetime.now(UTC)

    try:
        uow = SqlAlchemyUnitOfWork(session_factory)
        async with uow:
            user = await uow.user.create_user(
                username="stale-revoke-user",
                email="stale-revoke-user@example.com",
                role=UserRole.USER,
            )
            assert user.id is not None
            session = await uow.refresh_session.add(
                RefreshSession(
                    user_id=user.id,
                    token_hash=_hash(41),
                    token_family_id=uuid.uuid4(),
                    expires_at=now + timedelta(days=30),
                )
            )
            assert session.id is not None
            session_id = session.id
            await uow.commit()

        async with AsyncSession(engine) as stale_session:
            stale_result = await stale_session.execute(
                select(RefreshSessionModel).where(RefreshSessionModel.id == session_id)
            )
            stale_model = stale_result.scalar_one()
            assert stale_model.revoked_at is None

            async with AsyncSession(engine) as revoker_session:
                revoker = RefreshSessionRepository(revoker_session)
                assert await revoker.revoke(session_id, now) is True
                await revoker_session.commit()

            assert stale_model.revoked_at is None
            stale_repo = RefreshSessionRepository(stale_session)
            assert await stale_repo.revoke(session_id, now + timedelta(seconds=1)) is False
            await stale_session.rollback()

        verifier_uow = SqlAlchemyUnitOfWork(session_factory)
        async with verifier_uow:
            refreshed = await verifier_uow.refresh_session.get_by_id(session_id)
            assert refreshed is not None
            assert refreshed.revoked_at == now
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_refresh_session_token_hash_is_unique(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """The token hash unique index should prevent duplicate refresh session issuance."""
    now = datetime.now(UTC)

    async with pg_uow:
        created_user = await pg_uow.user.create_user(
            username="unique-refresh-user",
            email="unique-refresh-user@example.com",
            role=UserRole.USER,
        )
        assert created_user.id is not None

        await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=created_user.id,
                token_hash=_hash(20),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        with pytest.raises(IntegrityError):
            await pg_uow.refresh_session.add(
                RefreshSession(
                    user_id=created_user.id,
                    token_hash=_hash(20),
                    token_family_id=uuid.uuid4(),
                    expires_at=now + timedelta(days=30),
                )
            )


@pytest.mark.asyncio
async def test_revoke_all_for_user_skips_already_revoked_sessions(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """revoke_all_for_user skips sessions already revoked and does not double-count them."""
    now = datetime.now(UTC)
    earlier = now - timedelta(hours=1)

    async with pg_uow:
        user = await pg_uow.user.create_user(
            username="mixed-revoke-user",
            email="mixed-revoke-user@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None

        # Use UUID-based hashes to avoid collisions with other tests
        unique_hash_active = RefreshTokenHash.validate(uuid.uuid4().hex * 2)
        unique_hash_revoked = RefreshTokenHash.validate(uuid.uuid4().hex * 2)

        await pg_uow.refresh_session.add(
            RefreshSession(
                user_id=user.id,
                token_hash=unique_hash_active,
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=30),
            )
        )
        already_revoked = RefreshSession(
            user_id=user.id,
            token_hash=unique_hash_revoked,
            token_family_id=uuid.uuid4(),
            expires_at=now + timedelta(days=30),
        )
        already_revoked.revoked_at = earlier
        await pg_uow.refresh_session.add(already_revoked)
        await pg_uow.commit()

    async with pg_uow:
        count = await pg_uow.refresh_session.revoke_all_for_user(user.id, now)
        assert count == 1
        await pg_uow.commit()
