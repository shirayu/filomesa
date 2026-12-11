"""Tests for get_current_admin_user authorization dependency."""

import uuid

import pytest
from fastapi import HTTPException, status

from filomesa.domain.entities.user import User
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.admin.auth import get_current_admin_user
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.usecase.auth.get_current_user import AuthMethod


def make_auth_context(user: User) -> CurrentAuthContext:
    """Build an authenticated context for admin dependency tests."""
    return CurrentAuthContext(
        user=user,
        auth_method=AuthMethod.SESSION,
        token_source=AuthTokenSource.HEADER,
        effective_role=user.role,
    )


class TestGetCurrentAdminUser:
    """Test cases for get_current_admin_user dependency."""

    @pytest.fixture
    def admin_user(self) -> User:
        """Sample admin user for testing."""
        return User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )

    @pytest.fixture
    def regular_user(self) -> User:
        """Sample regular user for testing."""
        return User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="user",
            email="user@example.com",
            role=UserRole.USER,
            is_active=True,
        )

    @pytest.mark.asyncio
    async def test_get_current_admin_user_success(self, admin_user: User) -> None:
        """Admin users should pass through."""
        result = await get_current_admin_user(current_auth=make_auth_context(admin_user))

        assert result == admin_user
        assert result.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_get_current_admin_user_regular_user_forbidden(self, regular_user: User) -> None:
        """Regular users should be forbidden from admin endpoints."""
        with pytest.raises(HTTPException) as exc_info:
            await get_current_admin_user(current_auth=make_auth_context(regular_user))

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
        assert exc_info.value.__cause__ is not None
        assert isinstance(exc_info.value.__cause__, AppException)
