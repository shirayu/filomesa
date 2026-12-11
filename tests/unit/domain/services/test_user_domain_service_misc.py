"""Tests for User Domain Service - miscellaneous operations."""

import pytest

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.user_role import UserRole
from tests.unit.stubs.user_repositories import StubUserRepository


class TestUserDomainServiceMisc:
    """Test cases for UserDomainService miscellaneous operations."""

    @pytest.mark.asyncio
    async def test_delete_user_success(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test deleting user successfully."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.delete_user(sample_user.id)

        assert result is True
        user_repository_stub.delete_user_calls.assert_called_once_with(sample_user.id)

    @pytest.mark.asyncio
    async def test_delete_user_rejects_last_active_admin(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Deleting the only active administrator is rejected before mutation."""
        assert sample_user.id is not None
        sample_user.role = UserRole.ADMIN
        user_repository_stub.add_user(sample_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.delete_user(sample_user.id)

        assert exc_info.value.error_code is ValidationErrorCode.LAST_ACTIVE_ADMIN_PROTECTED
        user_repository_stub.delete_user_calls.assert_not_called()
        user_repository_stub.get_active_admins_for_update_calls.assert_called_once()
        user_repository_stub.get_user_by_id_for_update_calls.assert_called_once_with(sample_user.id)

    @pytest.mark.asyncio
    async def test_list_users(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test listing users."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.list_users(offset=0, limit=10)

        assert result == [sample_user]
        user_repository_stub.list_users_calls.assert_called_once_with(0, 10)

    @pytest.mark.asyncio
    async def test_list_users_negative_offset(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test listing users with negative offset."""
        await user_domain_service.list_users(offset=-1, limit=10)

        user_repository_stub.list_users_calls.assert_called_once_with(0, 10)

    @pytest.mark.asyncio
    async def test_list_users_invalid_limit(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test listing users with invalid limit."""
        await user_domain_service.list_users(offset=0, limit=2000)
        await user_domain_service.list_users(offset=0, limit=0)

        assert len(user_repository_stub.list_users_calls.calls) == 2
        first_call = user_repository_stub.list_users_calls.calls[0][0]
        second_call = user_repository_stub.list_users_calls.calls[1][0]
        assert first_call == (0, UserSettings.DEFAULT_USERS_PER_PAGE)
        assert second_call == (0, UserSettings.DEFAULT_USERS_PER_PAGE)

    @pytest.mark.asyncio
    async def test_count_users(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
        sample_admin: User,
    ) -> None:
        """Test counting users."""
        assert sample_user.id is not None
        assert sample_admin.id is not None
        user_repository_stub.add_user(sample_user)
        user_repository_stub.add_user(sample_admin)

        result = await user_domain_service.count_users()

        assert result == 2
        user_repository_stub.count_users_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_authenticate_user_success(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test authenticating user successfully."""
        sample_user.username = "testuser"
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.authenticate_user("testuser", "password123")

        assert result == sample_user
        user_repository_stub.get_user_by_username_calls.assert_called_once_with("testuser")

    @pytest.mark.asyncio
    async def test_authenticate_user_empty_credentials(self, user_domain_service: UserDomainService) -> None:
        """Test authenticating user with empty credentials."""
        result = await user_domain_service.authenticate_user("", "password")
        assert result is None

        result = await user_domain_service.authenticate_user("username", "")
        assert result is None

    @pytest.mark.asyncio
    async def test_authenticate_user_not_found(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test authenticating non-existent user."""
        result = await user_domain_service.authenticate_user("testuser", "password123")

        assert result is None
        user_repository_stub.get_user_by_username_calls.assert_called_once_with("testuser")

    @pytest.mark.asyncio
    async def test_authenticate_user_inactive(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test authenticating inactive user."""
        sample_user.username = "testuser"
        sample_user.is_active = False
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.authenticate_user("testuser", "password123")

        assert result is None
