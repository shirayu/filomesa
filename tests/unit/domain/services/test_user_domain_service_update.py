"""Tests for User Domain Service - update_user operations."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.user_role import UserRole
from tests.unit.stubs.user_repositories import StubUserRepository


class TestUserDomainServiceUpdate:
    """Test cases for UserDomainService update_user operations."""

    @pytest.mark.asyncio
    async def test_update_user_username(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test updating user username."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)
        user_repository_stub.get_user_by_username_calls.assert_not_called()

        result = await user_domain_service.update_user(sample_user.id, username="newuser")

        assert result.username == "newuser"
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_username_same_skips_lookup(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Updating with same username should not query repository for duplicates."""
        assert sample_user.id is not None
        sample_user.username = "existinguser"
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.update_user(sample_user.id, username="ExistingUser")

        assert result.username == "existinguser"
        user_repository_stub.get_user_by_username_calls.assert_not_called()
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_not_found(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test updating non-existent user."""
        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(uuid4(), username="newuser")

        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.FIELD_INVALID
        user_repository_stub.update_user_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_user_duplicate_username(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test updating user with duplicate username."""
        assert sample_user.id is not None
        sample_user.username = "original"
        user_repository_stub.add_user(sample_user)
        other_user = User(id=uuid4(), username="existinguser", role=UserRole.USER)
        user_repository_stub.add_user(other_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(sample_user.id, username="existinguser")

        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.USER_ALREADY_EXISTS

    @pytest.mark.asyncio
    async def test_update_user_invalid_username(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Invalid username should map ValueError to AppException."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(sample_user.id, username="ab")

        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.FIELD_INVALID
        user_repository_stub.update_user_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_user_email(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test updating user email."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.update_user(sample_user.id, email="newemail@example.com")

        assert result.email == "newemail@example.com"
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_email_same_skips_duplicate_lookup(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Updating with the same email should not query for duplicates."""
        assert sample_user.id is not None
        sample_user.email = "user@example.com"
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.update_user(sample_user.id, email="user@example.com")

        assert result.email == "user@example.com"
        user_repository_stub.get_user_by_email_calls.assert_not_called()
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_email_duplicate(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Updating to an existing email should raise EMAIL_ALREADY_EXISTS."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)
        other_user = User(
            id=uuid4(),
            username="other",
            email="duplicate@example.com",
            role=UserRole.USER,
        )
        user_repository_stub.add_user(other_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(sample_user.id, email="duplicate@example.com")

        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.EMAIL_ALREADY_EXISTS
        user_repository_stub.update_user_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_password_rejects_repository_result_without_id(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)
        user_repository_stub.update_user = AsyncMock(
            spec=UserRepositoryInterface,
            return_value=User(username=sample_user.username),
        )

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(sample_user.id, password="ValidPass456!")

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING

    @pytest.mark.asyncio
    async def test_update_user_role(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test updating user role."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.update_user(sample_user.id, role=UserRole.ADMIN)

        assert result.role == UserRole.ADMIN
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_is_active(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test updating user active status."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.update_user(sample_user.id, is_active=False)

        assert result.is_active is False
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_rejects_last_active_admin_removal(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Demotion of the only active administrator is rejected before mutation."""
        assert sample_user.id is not None
        sample_user.role = UserRole.ADMIN
        user_repository_stub.add_user(sample_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(sample_user.id, role=UserRole.USER)

        assert exc_info.value.error_code is ValidationErrorCode.LAST_ACTIVE_ADMIN_PROTECTED
        user_repository_stub.update_user_calls.assert_not_called()
        user_repository_stub.get_active_admins_for_update_calls.assert_called_once()
        user_repository_stub.get_user_by_id_for_update_calls.assert_called_once_with(sample_user.id)
        assert sample_user.role is UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_update_user_does_not_guard_non_admin_removal(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Removing a non-admin does not apply the active-admin invariant."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.update_user(sample_user.id, is_active=False)

        assert result.is_active is False
        user_repository_stub.get_active_admins_for_update_calls.assert_called_once()
        user_repository_stub.update_user_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_weak_password_raises(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Weak password updates should raise FIELD_INVALID."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.update_user(sample_user.id, password="weak")

        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.FIELD_INVALID
        user_repository_stub.update_user_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_user_password_hash_is_sent_to_credential_repository_without_plaintext(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Password reset should pass only the generated hash to persistence."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        await user_domain_service.update_user(sample_user.id, password="NewPassword123!")

        assert user_repository_stub._passwords["testuser"] == "hashed_NewPassword123!"
        user_repository_stub.update_user_calls.assert_called_once()
