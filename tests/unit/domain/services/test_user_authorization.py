"""Tests for locked active-administrator authorization."""

import uuid

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.user_authorization import UserAuthorizationDomainService
from filomesa.domain.value_objects.user_role import UserRole
from tests.unit.stubs.user_repositories import StubUserRepository


@pytest.mark.asyncio
async def test_require_active_admin_accepts_active_administrator() -> None:
    repository = StubUserRepository()
    admin_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    repository._users[admin_id] = User(
        id=admin_id,
        username="admin",
        email="admin@example.com",
        role=UserRole.ADMIN,
        is_active=True,
    )

    await UserAuthorizationDomainService(repository).require_active_admin(admin_id)

    repository.get_active_admins_for_update_calls.assert_called_once()


@pytest.mark.asyncio
async def test_require_active_admin_rejects_non_admin_or_inactive_user() -> None:
    repository = StubUserRepository()
    user_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    repository._users[user_id] = User(
        id=user_id,
        username="user",
        email="user@example.com",
        role=UserRole.USER,
        is_active=True,
    )

    with pytest.raises(AppException) as exc_info:
        await UserAuthorizationDomainService(repository).require_active_admin(user_id)

    assert exc_info.value.error_code is AuthErrorCode.USER_NOT_FOUND
