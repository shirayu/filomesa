"""Tests for authenticated browser session management use cases."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.auth_session_repository import (
    AuthSessionActiveQueryRepositoryInterface,
    AuthSessionRepositoryInterface,
)
from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import (
    UserId,
    generate_auth_session_id,
    generate_refresh_session_id,
    generate_refresh_token_family_id,
)
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.usecase.auth.session_management import (
    ListAuthSessionsUseCase,
    ListAuthSessionsUseCaseRequest,
    LogoutAllUseCase,
    LogoutAllUseCaseRequest,
    RevokeAuthSessionUseCase,
    RevokeAuthSessionUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _auth_hash(seed: str) -> AuthSessionTokenHash:
    return AuthSessionTokenHash.validate(seed * 64)


def _refresh_hash(seed: str) -> RefreshTokenHash:
    return RefreshTokenHash.validate(seed * 64)


async def _add_pair(
    uow: StubUnitOfWork,
    user_id: UserId,
    *,
    created_at: datetime,
    last_seen_at: datetime | None = None,
) -> tuple[AuthSession, RefreshSession]:
    refresh = RefreshSession(
        id=generate_refresh_session_id(),
        user_id=user_id,
        token_hash=_refresh_hash("b"),
        token_family_id=generate_refresh_token_family_id(),
        expires_at=NOW + timedelta(days=1),
    )
    auth = AuthSession(
        id=generate_auth_session_id(),
        user_id=user_id,
        token_hash=_auth_hash("a"),
        expires_at=NOW + timedelta(hours=1),
        created_at=created_at,
        last_seen_at=last_seen_at,
        refresh_session_id=refresh.id,
        token_family_id=refresh.token_family_id,
    )
    await uow.refresh_session.add(refresh)
    await uow.auth_session.add(auth)
    return auth, refresh


@pytest.fixture
def user(stub_uow: StubUnitOfWork, sample_user_factory: Callable[..., User]) -> User:
    result = sample_user_factory()
    assert result.id is not None
    stub_uow._user._users[result.id] = result
    return result


@pytest.fixture
def stub_uow() -> StubUnitOfWork:
    result = StubUnitOfWork()
    result.freeze_database_clock(NOW)
    return result


@pytest.mark.asyncio
async def test_list_auth_sessions_is_active_ordered_and_current_marked(stub_uow: StubUnitOfWork, user: User) -> None:
    assert user.id is not None
    first, _ = await _add_pair(stub_uow, user.id, created_at=NOW - timedelta(days=3), last_seen_at=None)
    second, _ = await _add_pair(
        stub_uow, user.id, created_at=NOW - timedelta(days=2), last_seen_at=NOW - timedelta(hours=1)
    )
    third, _ = await _add_pair(
        stub_uow, user.id, created_at=NOW - timedelta(days=1), last_seen_at=NOW - timedelta(hours=1)
    )
    assert first.id is not None
    assert second.id is not None
    assert third.id is not None
    expired, _ = await _add_pair(stub_uow, user.id, created_at=NOW, last_seen_at=NOW)
    expired.expires_at = NOW
    revoked, _ = await _add_pair(stub_uow, user.id, created_at=NOW + timedelta(minutes=1), last_seen_at=NOW)
    revoked.revoke(NOW)
    other_user = User(id=uuid.uuid4(), username="other", email="other@example.com")
    assert other_user.id is not None
    stub_uow._user._users[other_user.id] = other_user
    await _add_pair(stub_uow, other_user.id, created_at=NOW + timedelta(minutes=2), last_seen_at=NOW)

    result = await ListAuthSessionsUseCase(stub_uow).execute(
        ListAuthSessionsUseCaseRequest(user_id=user.id, current_auth_session_id=third.id)
    )

    assert [session.auth_session_id for session in result.sessions] == [third.id, second.id, first.id]
    assert [session.is_current for session in result.sessions] == [True, False, False]
    assert all(not hasattr(session, "token_hash") for session in result.sessions)
    stub_uow.assert_not_committed()


@pytest.mark.asyncio
async def test_list_auth_sessions_includes_family_device_label_and_null_for_legacy(
    stub_uow: StubUnitOfWork, user: User
) -> None:
    assert user.id is not None
    with_device, refresh = await _add_pair(stub_uow, user.id, created_at=NOW)
    legacy, _ = await _add_pair(stub_uow, user.id, created_at=NOW - timedelta(minutes=1))
    assert with_device.id is not None
    assert with_device.token_family_id is not None
    assert legacy.id is not None
    await stub_uow.auth_session_device_info.add(
        AuthSessionDeviceInfo(
            token_family_id=with_device.token_family_id, device_label="Firefox on Linux", created_at=NOW
        )
    )

    result = await ListAuthSessionsUseCase(stub_uow).execute(
        ListAuthSessionsUseCaseRequest(user_id=user.id, current_auth_session_id=legacy.id)
    )

    labels = {session.auth_session_id: session.device_label for session in result.sessions}
    assert labels[with_device.id] == "Firefox on Linux"
    assert labels[legacy.id] is None
    assert refresh.token_family_id == with_device.token_family_id


@pytest.mark.asyncio
async def test_revoke_auth_session_revokes_linked_refresh_and_rejects_current(
    stub_uow: StubUnitOfWork, user: User
) -> None:
    assert user.id is not None
    current, _ = await _add_pair(stub_uow, user.id, created_at=NOW)
    target, refresh = await _add_pair(stub_uow, user.id, created_at=NOW + timedelta(minutes=1))
    assert current.id is not None
    assert target.id is not None
    use_case = RevokeAuthSessionUseCase(stub_uow)

    await use_case.execute(
        RevokeAuthSessionUseCaseRequest(
            user_id=user.id,
            auth_session_id=target.id,
            current_auth_session_id=current.id,
        )
    )

    assert target.is_revoked()
    assert refresh.is_revoked()
    stub_uow.assert_committed()
    stub_uow.reset()

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            RevokeAuthSessionUseCaseRequest(
                user_id=user.id,
                auth_session_id=current.id,
                current_auth_session_id=current.id,
            )
        )
    assert exc_info.value.error_code == AuthErrorCode.SESSION_NOT_FOUND
    stub_uow.assert_not_committed()


@pytest.mark.asyncio
async def test_list_auth_sessions_rejects_session_without_id(stub_uow: StubUnitOfWork, user: User) -> None:
    assert user.id is not None
    session = AuthSession(
        user_id=user.id,
        token_hash=_auth_hash("a"),
        expires_at=NOW + timedelta(hours=1),
    )
    stub_uow._auth_session.list_active_for_user = AsyncMock(
        spec=AuthSessionActiveQueryRepositoryInterface.list_active_for_user,
        return_value=[session],
    )

    with pytest.raises(AppException) as exc_info:
        await ListAuthSessionsUseCase(stub_uow).execute(
            ListAuthSessionsUseCaseRequest(
                user_id=user.id,
                current_auth_session_id=generate_auth_session_id(),
            )
        )

    assert exc_info.value.error_code == AuthErrorCode.SESSION_NOT_FOUND
    stub_uow.assert_not_committed()


@pytest.mark.asyncio
async def test_revoke_auth_session_maps_race_lost_revoke_to_not_found(stub_uow: StubUnitOfWork, user: User) -> None:
    assert user.id is not None
    target, _ = await _add_pair(stub_uow, user.id, created_at=NOW)
    assert target.id is not None
    current_id = generate_auth_session_id()
    stub_uow._auth_session.revoke = AsyncMock(spec=AuthSessionRepositoryInterface.revoke, return_value=False)

    with pytest.raises(AppException) as exc_info:
        await RevokeAuthSessionUseCase(stub_uow).execute(
            RevokeAuthSessionUseCaseRequest(
                user_id=user.id,
                auth_session_id=target.id,
                current_auth_session_id=current_id,
            )
        )

    assert exc_info.value.error_code == AuthErrorCode.SESSION_NOT_FOUND
    stub_uow.assert_not_committed()


@pytest.mark.asyncio
async def test_revoke_auth_session_does_not_require_linked_refresh_session(
    stub_uow: StubUnitOfWork, user: User
) -> None:
    assert user.id is not None
    target = AuthSession(
        id=generate_auth_session_id(),
        user_id=user.id,
        token_hash=_auth_hash("a"),
        expires_at=NOW + timedelta(hours=1),
        refresh_session_id=None,
    )
    await stub_uow.auth_session.add(target)
    assert target.id is not None

    await RevokeAuthSessionUseCase(stub_uow).execute(
        RevokeAuthSessionUseCaseRequest(
            user_id=user.id,
            auth_session_id=target.id,
            current_auth_session_id=generate_auth_session_id(),
        )
    )

    assert target.is_revoked()
    stub_uow.assert_committed()


@pytest.mark.asyncio
async def test_logout_all_rejects_unknown_user(stub_uow: StubUnitOfWork) -> None:
    with pytest.raises(AppException) as exc_info:
        await LogoutAllUseCase(stub_uow).execute(LogoutAllUseCaseRequest(user_id=uuid.uuid4()))

    assert exc_info.value.error_code == AuthErrorCode.USER_NOT_FOUND
    stub_uow.assert_not_committed()


@pytest.mark.asyncio
async def test_logout_all_returns_zero_and_revokes_every_session(stub_uow: StubUnitOfWork, user: User) -> None:
    assert user.id is not None
    first, first_refresh = await _add_pair(stub_uow, user.id, created_at=NOW)
    second, second_refresh = await _add_pair(stub_uow, user.id, created_at=NOW + timedelta(minutes=1))
    assert first.id is not None
    assert second.id is not None

    result = await LogoutAllUseCase(stub_uow).execute(LogoutAllUseCaseRequest(user_id=user.id))

    assert result.remaining_active_session_count == 0
    assert first.is_revoked() and second.is_revoked()
    assert first_refresh.is_revoked() and second_refresh.is_revoked()
    stub_uow.assert_committed()
