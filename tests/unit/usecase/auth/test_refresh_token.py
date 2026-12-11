"""Tests for RefreshTokenUseCase."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
from filomesa.domain.value_objects.identifiers import (
    generate_refresh_session_id,
    generate_refresh_token_family_id,
)
from filomesa.domain.value_objects.refresh_token import PlainRefreshToken, RefreshTokenHash
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.auth.refresh_token import (
    RefreshTokenUseCase,
    RefreshTokenUseCaseRequest,
    RefreshTokenUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_auth_session_token_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_PLAIN_TOKEN = "a" * 43
_TOKEN_HASH = "a" * 64
_TOKEN_HASH_2 = "b" * 64
_TOKEN_HASH_3 = "c" * 64
_TOKEN_HASH_4 = "d" * 64


def _stub_rt_service(token_hash: str = _TOKEN_HASH) -> RefreshTokenDomainService:
    hash_val = RefreshTokenHash.validate(token_hash)
    svc = MagicMock(spec=RefreshTokenDomainService)
    svc.create_token_pair.return_value = (
        PlainRefreshToken.validate("b" * 43),
        RefreshTokenHash.validate(_TOKEN_HASH_2),
    )
    svc.hash_token.return_value = hash_val
    return svc


def _make_active_session(
    user_id: Any,
    token_hash: str = _TOKEN_HASH,
    *,
    family_id: Any | None = None,
    rotated_from_id: Any | None = None,
    revoked_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> RefreshSession:
    return RefreshSession(
        id=generate_refresh_session_id(),
        user_id=user_id,
        token_hash=RefreshTokenHash.validate(token_hash),
        token_family_id=family_id or generate_refresh_token_family_id(),
        expires_at=expires_at or (datetime.now(UTC) + timedelta(days=30)),
        revoked_at=revoked_at,
        rotated_from_id=rotated_from_id,
    )


def _make_user(user_id: Any | None = None) -> User:
    return User(
        id=user_id or uuid.UUID("00000000-0000-0000-0000-000000000001"),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _make_use_case(uow: StubUnitOfWork, rt_service: RefreshTokenDomainService | None = None) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(
        auth_session_token_domain_service=create_stub_auth_session_token_domain_service(),
        refresh_token_domain_service=rt_service or _stub_rt_service(),
        uow=uow,
        access_session_expire_seconds=600,
        refresh_token_expire_seconds=2592000,
    )


def _add_user(uow: StubUnitOfWork, user: User) -> None:
    uow.user.add_user(user)


async def _setup_user_and_session(
    uow: StubUnitOfWork, token_hash: str = _TOKEN_HASH, family_id: Any | None = None
) -> tuple[User, RefreshSession]:
    """Create a user directly in the stub UoW storage and add an active refresh session."""

    user = _make_user()
    _add_user(uow, user)
    session = _make_active_session(user.id, token_hash=token_hash, family_id=family_id)
    await uow.refresh_session.add(session)
    return user, session


class TestRefreshTokenSuccess:
    @pytest.mark.asyncio
    async def test_refresh_returns_new_session_token(self) -> None:
        uow = StubUnitOfWork()
        await _setup_user_and_session(uow)
        uc = _make_use_case(uow)

        result = await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert isinstance(result, RefreshTokenUseCaseResponse)
        assert uow.user.get_user_by_id_for_update_calls.call_count == 1
        assert len(result.plain_session_token) >= 32
        assert result.session_expires_at > datetime.now(UTC)
        assert len(result.plain_refresh_token) >= 32
        assert len(uow.auth_session.sessions) == 1
        assert uow.auth_session_device_info.device_infos == {}

    @pytest.mark.asyncio
    async def test_refresh_revokes_old_session(self) -> None:
        uow = StubUnitOfWork()
        _, session = await _setup_user_and_session(uow)
        uc = _make_use_case(uow)

        await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        session_id = session.id
        assert session_id is not None
        old = await uow.refresh_session.get_by_id(session_id)
        assert old is not None
        assert old.is_revoked()


class TestRefreshTokenRejections:
    @pytest.mark.asyncio
    async def test_rejects_missing_session(self) -> None:
        uow = StubUnitOfWork()
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_rejects_session_for_missing_user(self) -> None:
        uow = StubUnitOfWork()
        missing_user_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
        session = _make_active_session(missing_user_id)
        await uow.refresh_session.add(session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.USER_NOT_FOUND

    @pytest.mark.asyncio
    async def test_locks_user_before_revoking_refresh_session(self) -> None:
        uow = StubUnitOfWork()
        user, session = await _setup_user_and_session(uow)
        call_order: list[str] = []
        user_repo = uow.user
        refresh_repo = uow.refresh_session

        original_lock = user_repo.get_user_by_id_for_update
        original_revoke = refresh_repo.revoke

        async def lock_user(user_id: Any) -> User | None:
            call_order.append("lock-user")
            return await original_lock(user_id)

        async def revoke_session(session_id: Any, revoked_at: datetime) -> bool:
            call_order.append("revoke-session")
            return await original_revoke(session_id, revoked_at)

        user_repo.get_user_by_id_for_update = lock_user  # pyright: ignore[reportAttributeAccessIssue]  # test-only method spy
        refresh_repo.revoke = revoke_session  # pyright: ignore[reportAttributeAccessIssue]  # test-only method spy
        assert user.id == session.user_id

        uc = _make_use_case(uow)
        await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert call_order == ["lock-user", "revoke-session"]

    @pytest.mark.asyncio
    async def test_rejects_expired_session(self) -> None:
        uow = StubUnitOfWork()
        user = _make_user()

        _add_user(uow, user)
        session = _make_active_session(user.id, expires_at=datetime.now(UTC) - timedelta(seconds=1))
        await uow.refresh_session.add(session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_EXPIRED

    @pytest.mark.asyncio
    async def test_rejects_inactive_user(self) -> None:
        uow = StubUnitOfWork()
        user = _make_user()
        user.is_active = False

        _add_user(uow, user)
        session = _make_active_session(user.id)
        await uow.refresh_session.add(session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.USER_INACTIVE

    @pytest.mark.asyncio
    async def test_rejects_expired_user(self) -> None:
        uow = StubUnitOfWork()
        user = _make_user()
        database_now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        uow._database_clock.now = database_now
        user.expires_at = database_now

        _add_user(uow, user)
        session = _make_active_session(user.id, expires_at=database_now + timedelta(minutes=1))
        await uow.refresh_session.add(session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.USER_INACTIVE


class TestRefreshTokenParseToken:
    @pytest.mark.asyncio
    async def test_parse_token_wraps_app_exception_for_too_short_token(self) -> None:
        """_parse_token should re-raise AppException(TOKEN_INVALID) for invalid plain tokens."""
        uow = StubUnitOfWork()
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token="short"))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID


class TestRefreshTokenUserIdMissingGuard:
    @pytest.mark.asyncio
    async def test_rejects_user_whose_id_is_none(self) -> None:
        """USER_ID_MISSING is raised when the resolved user has id=None."""
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000099")
        uow = StubUnitOfWork()

        # Inject a user with id=None directly into the stub storage so get_user_by_id returns it.
        user_without_id = User(
            id=None,
            username="ghostuser",
            email="ghost@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        uow.user._users[user_id] = user_without_id  # pyright: ignore[reportPrivateUsage]  # test-only direct injection

        session = _make_active_session(user_id)
        await uow.refresh_session.add(session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.USER_ID_MISSING


class TestRefreshTokenSessionIdGuard:
    @pytest.mark.asyncio
    async def test_rejects_session_when_session_id_is_none(self) -> None:
        """Use case must reject a session whose id is None."""
        user = _make_user()
        uow = StubUnitOfWork()
        _add_user(uow, user)

        stub_repo = uow.refresh_session
        fixed_id = generate_refresh_session_id()
        assert user.id is not None
        session_with_none_id = RefreshSession(
            id=None,
            user_id=user.id,
            token_hash=RefreshTokenHash.validate(_TOKEN_HASH),
            token_family_id=generate_refresh_token_family_id(),
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        stub_repo.sessions[fixed_id] = session_with_none_id

        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID


class TestRefreshTokenFamilyRevocation:
    def _insert_user(self, uow: StubUnitOfWork, user: User) -> None:
        _add_user(uow, user)

    @pytest.mark.asyncio
    async def test_reused_revoked_token_triggers_family_revocation(self) -> None:
        """Reusing an already-revoked token (with no recent parent) revokes the whole family."""
        user = _make_user()
        uow = StubUnitOfWork()
        self._insert_user(uow, user)
        family_id = generate_refresh_token_family_id()
        # Revoked more than grace window ago
        revoked_at = datetime.now(UTC) - timedelta(seconds=120)
        revoked_session = _make_active_session(user.id, family_id=family_id, revoked_at=revoked_at)
        await uow.refresh_session.add(revoked_session)
        # Still-active sibling in the same family
        active_session = _make_active_session(user.id, token_hash=_TOKEN_HASH_3, family_id=family_id)
        await uow.refresh_session.add(active_session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        assert revoked_session.is_revoked()
        assert active_session.is_revoked()

    @pytest.mark.asyncio
    async def test_grace_window_avoids_family_revocation(self) -> None:
        """Reusing a token revoked within the grace window raises 401 without revoking the family."""
        user = _make_user()
        uow = StubUnitOfWork()
        self._insert_user(uow, user)
        family_id = generate_refresh_token_family_id()
        # Parent session revoked just 5 seconds ago (within grace)
        parent = _make_active_session(user.id, token_hash=_TOKEN_HASH_2, family_id=family_id)
        parent.revoked_at = datetime.now(UTC) - timedelta(seconds=5)
        await uow.refresh_session.add(parent)
        # The rotated-from-parent session (the one being reused)
        rotated = _make_active_session(
            user.id, token_hash=_TOKEN_HASH, family_id=family_id, revoked_at=datetime.now(UTC) - timedelta(seconds=2)
        )
        rotated.rotated_from_id = parent.id
        await uow.refresh_session.add(rotated)
        # Active new session still valid
        new_session = _make_active_session(user.id, token_hash=_TOKEN_HASH_4, family_id=family_id)
        await uow.refresh_session.add(new_session)
        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        # Active session should NOT be revoked (family intact)
        active_session_id = new_session.id
        assert active_session_id is not None
        active = await uow.refresh_session.get_by_id(active_session_id)
        assert active is not None
        assert not active.is_revoked()

    @pytest.mark.asyncio
    async def test_concurrent_tab_race_within_grace_avoids_family_revocation(self) -> None:
        """Two tabs submitting the same root session simultaneously (rotated_from_id=None).

        The first tab's request revokes the session and issues a new one. The second tab
        arrives with the same now-revoked token within the grace window. Family must survive.
        """
        user = _make_user()
        uow = StubUnitOfWork()
        self._insert_user(uow, user)
        family_id = generate_refresh_token_family_id()

        # The shared root session was revoked 5 seconds ago (Tab1 just rotated it)
        root_session = _make_active_session(
            user.id,
            token_hash=_TOKEN_HASH,
            family_id=family_id,
            revoked_at=datetime.now(UTC) - timedelta(seconds=5),
            # rotated_from_id is None — this is the original root session
        )
        await uow.refresh_session.add(root_session)

        # The active child session that Tab1 already received
        child_session = _make_active_session(user.id, token_hash=_TOKEN_HASH_2, family_id=family_id)
        await uow.refresh_session.add(child_session)

        uc = _make_use_case(uow)

        # Tab2 submits the same root token → should get TOKEN_INVALID but NOT family revocation
        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        child_id = child_session.id
        assert child_id is not None
        surviving = await uow.refresh_session.get_by_id(child_id)
        assert surviving is not None
        assert not surviving.is_revoked()

    @pytest.mark.asyncio
    async def test_concurrent_revoke_race_raises_token_invalid(self) -> None:
        """If revoke() returns False (another request won the race), raise TOKEN_INVALID.

        Simulates a concurrent refresh: the stub's revoke() is patched to return False
        as if a sibling request already revoked the session between our is_revoked() check
        and our own revoke() call.
        """
        from unittest.mock import AsyncMock, patch

        user = _make_user()
        uow = StubUnitOfWork()
        self._insert_user(uow, user)
        family_id = generate_refresh_token_family_id()

        session = _make_active_session(user.id, token_hash=_TOKEN_HASH, family_id=family_id)
        await uow.refresh_session.add(session)

        stub_repo = uow.refresh_session

        async def revoke_returns_false(session_id: object, revoked_at: object) -> bool:
            return False

        uc = _make_use_case(uow)

        with patch.object(stub_repo, "revoke", AsyncMock(spec=stub_repo.revoke, side_effect=revoke_returns_false)):
            with pytest.raises(AppException) as exc:
                await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        # Family must NOT be revoked — this is a race, not a replay attack
        assert not session.is_revoked()

    @pytest.mark.asyncio
    async def test_stale_revoked_root_session_triggers_family_revocation(self) -> None:
        """A root session (rotated_from_id=None) revoked longer ago than the grace window
        is treated as a potential replay attack and revokes the whole family.
        """
        user = _make_user()
        uow = StubUnitOfWork()
        self._insert_user(uow, user)
        family_id = generate_refresh_token_family_id()

        root_session = _make_active_session(
            user.id,
            token_hash=_TOKEN_HASH,
            family_id=family_id,
            revoked_at=datetime.now(UTC) - timedelta(seconds=120),
        )
        await uow.refresh_session.add(root_session)

        child_session = _make_active_session(user.id, token_hash=_TOKEN_HASH_2, family_id=family_id)
        await uow.refresh_session.add(child_session)

        uc = _make_use_case(uow)

        with pytest.raises(AppException) as exc:
            await uc.execute(RefreshTokenUseCaseRequest(plain_refresh_token=_PLAIN_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        assert root_session.is_revoked()
        assert child_session.is_revoked()
