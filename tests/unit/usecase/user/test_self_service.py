"""Tests for authenticated-user self-service use cases."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.api_key_repository import ApiKeyUserRevokerRepositoryInterface
from filomesa.domain.repositories.auth_session_repository import AuthSessionUserRevokerRepositoryInterface
from filomesa.domain.repositories.refresh_session_repository import RefreshSessionUserRevokerRepositoryInterface
from filomesa.domain.services.password_service import PasswordHasherInterface
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.user import (
    ChangePasswordUseCase,
    ChangePasswordUseCaseRequest,
    UpdateProfileUseCase,
    UpdateProfileUseCaseRequest,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _user(user_id: uuid.UUID) -> User:
    return User(id=user_id, username="testuser", email="old@example.com")


@pytest.mark.asyncio
async def test_update_profile_scopes_mutation_to_the_authenticated_user() -> None:
    user_id = uuid.uuid4()
    uow = StubUnitOfWork()
    uow.user.add_user(_user(user_id))

    result = await UpdateProfileUseCase(uow, create_stub_password_domain_service()).execute(
        UpdateProfileUseCaseRequest(user_id=user_id, username="RenamedUser", email="new@example.com")
    )

    assert result.user.id == user_id
    assert result.user.username == "renameduser"
    assert result.user.email == "new@example.com"
    uow.assert_committed()
    uow.user.get_user_by_id_for_update_calls.assert_called_once_with(user_id)


@pytest.mark.asyncio
async def test_update_profile_raises_when_user_not_found() -> None:
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await UpdateProfileUseCase(uow, create_stub_password_domain_service()).execute(
            UpdateProfileUseCaseRequest(user_id=uuid.uuid4(), username="RenamedUser")
        )

    assert exc_info.value.error_code is AuthErrorCode.USER_NOT_FOUND
    uow.assert_not_committed()
    uow.assert_rolled_back()


@pytest.mark.asyncio
async def test_change_password_updates_hash_and_revokes_all_sessions() -> None:
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow = StubUnitOfWork()
    uow.user.add_user(_user(user_id), hashed_password="hashed_CurrentPass123!")
    await uow.auth_session.add(
        AuthSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=AuthSessionTokenHash.validate("a" * 64),
            expires_at=now + timedelta(hours=1),
        )
    )
    await uow.refresh_session.add(
        RefreshSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=RefreshTokenHash.validate("b" * 64),
            token_family_id=uuid.uuid4(),
            expires_at=now + timedelta(days=1),
        )
    )
    api_key = ApiKey(
        id=uuid.uuid4(),
        name="old-key",
        scope=UserRole.USER,
        is_active=True,
        last_used_at=None,
        expires_at=None,
        created_at=now,
        created_by=user_id,
    )
    uow.api_key.add_api_key(api_key)

    await ChangePasswordUseCase(uow, create_stub_password_domain_service()).execute(
        ChangePasswordUseCaseRequest(
            user_id=user_id,
            current_password="CurrentPass123!",
            new_password="NewPassword456!",
        )
    )

    assert uow.user._passwords["testuser"] == "hashed_NewPassword456!"
    assert all(session.revoked_at is not None for session in uow.auth_session.sessions.values())
    assert all(session.revoked_at is not None for session in uow.refresh_session.sessions.values())
    assert api_key.is_active is False
    uow.api_key_user_revoker.deactivate_all_for_user_calls.assert_called_once_with(user_id)
    uow.assert_committed()
    uow.local_credential.get_password_hash_for_update_calls.assert_called_once_with(user_id)


@pytest.mark.asyncio
async def test_change_password_rejects_wrong_current_password_without_mutation() -> None:
    user_id = uuid.uuid4()
    uow = StubUnitOfWork()
    uow.user.add_user(_user(user_id), hashed_password="hashed_CurrentPass123!")

    with pytest.raises(AppException) as exc_info:
        await ChangePasswordUseCase(uow, create_stub_password_domain_service()).execute(
            ChangePasswordUseCaseRequest(
                user_id=user_id,
                current_password="WrongPass123!",
                new_password="NewPassword456!",
            )
        )

    assert exc_info.value.error_code is AuthErrorCode.INVALID_CREDENTIALS
    assert uow.user._passwords["testuser"] == "hashed_CurrentPass123!"
    uow.assert_not_committed()
    uow.assert_rolled_back()


@pytest.mark.asyncio
async def test_change_password_raises_when_user_not_found() -> None:
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await ChangePasswordUseCase(uow, create_stub_password_domain_service()).execute(
            ChangePasswordUseCaseRequest(
                user_id=uuid.uuid4(),
                current_password="CurrentPass123!",
                new_password="NewPassword456!",
            )
        )

    assert exc_info.value.error_code is AuthErrorCode.USER_NOT_FOUND
    uow.assert_not_committed()
    uow.assert_rolled_back()


@pytest.mark.parametrize("failure_stage", ["hash", "auth_session_revoke", "refresh_session_revoke", "api_key_revoke"])
@pytest.mark.asyncio
async def test_change_password_rolls_back_when_mutation_stage_fails(
    failure_stage: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    uow = StubUnitOfWork()
    uow.user.add_user(_user(user_id), hashed_password="hashed_CurrentPass123!")
    password_service = create_stub_password_domain_service()

    if failure_stage == "hash":
        monkeypatch.setattr(
            password_service._password_hasher,
            "hash_password",
            AsyncMock(spec=PasswordHasherInterface, side_effect=RuntimeError("hash failed")),
        )
    elif failure_stage == "auth_session_revoke":
        monkeypatch.setattr(
            uow.auth_session,
            "revoke_all_for_user",
            AsyncMock(
                spec=AuthSessionUserRevokerRepositoryInterface, side_effect=RuntimeError("auth session revoke failed")
            ),
        )
    elif failure_stage == "refresh_session_revoke":
        monkeypatch.setattr(
            uow.refresh_session,
            "revoke_all_for_user",
            AsyncMock(
                spec=RefreshSessionUserRevokerRepositoryInterface,
                side_effect=RuntimeError("refresh session revoke failed"),
            ),
        )
    else:
        monkeypatch.setattr(
            uow.api_key_user_revoker,
            "deactivate_all_for_user",
            AsyncMock(spec=ApiKeyUserRevokerRepositoryInterface, side_effect=RuntimeError("API key revoke failed")),
        )

    with pytest.raises(RuntimeError):
        await ChangePasswordUseCase(uow, password_service).execute(
            ChangePasswordUseCaseRequest(
                user_id=user_id,
                current_password="CurrentPass123!",
                new_password="NewPassword456!",
            )
        )

    uow.assert_not_committed()
    uow.assert_rolled_back()
