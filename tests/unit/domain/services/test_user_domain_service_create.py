"""Tests for User Domain Service - create_user operations."""

from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.user_role import UserRole
from tests.unit.stubs.user_repositories import StubUserRepository


class TestUserDomainServiceCreate:
    """Test cases for UserDomainService create_user operations."""

    @pytest.mark.asyncio
    async def test_create_user_success(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test creating a new user successfully."""
        result = await user_domain_service.create_user(
            username="TestUser",
            email="test@example.com",
            password="ValidPass123!",
        )

        assert result.username == "testuser"
        assert result.email == "test@example.com"
        user_repository_stub.get_user_by_username_calls.assert_called_once_with("testuser")
        args, _ = user_repository_stub.create_user_calls.get_last_call_args()
        assert args[0] == "testuser"
        assert args[1] == "test@example.com"
        assert args[2] == UserRole.USER
        assert user_repository_stub._passwords["testuser"].startswith("hashed_ValidPass123")

    @pytest.mark.asyncio
    async def test_create_user_invalid_username(self, user_domain_service: UserDomainService) -> None:
        """Test creating user with invalid username."""
        with pytest.raises(AppException) as exc_info:
            await user_domain_service.create_user(
                username="ab",
                email="test@example.com",
                password="ValidPass123!",
            )
        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_create_user_weak_password(self, user_domain_service: UserDomainService) -> None:
        """Test creating user with weak password."""
        with pytest.raises(AppException) as exc_info:
            await user_domain_service.create_user(
                username="testuser",
                email="test@example.com",
                password="weak",
            )
        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_create_user_duplicate_username(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test creating user with duplicate username."""
        sample_user.username = "testuser"
        user_repository_stub.add_user(sample_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.create_user(
                username="testuser",
                email="new@example.com",
                password="ValidPass123!",
            )
        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.USER_ALREADY_EXISTS

    @pytest.mark.asyncio
    async def test_create_user_duplicate_email(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test creating user with duplicate email."""
        sample_user.email = "test@example.com"
        sample_user.username = "existing"
        user_repository_stub.add_user(sample_user)

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.create_user(
                username="newuser",
                email="test@example.com",
                password="ValidPass123!",
            )
        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.EMAIL_ALREADY_EXISTS

    @pytest.mark.asyncio
    async def test_create_user_without_email(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test creating user without email."""
        result = await user_domain_service.create_user(
            username="testuser",
            email=None,
            password="ValidPass123!",
        )

        assert result.username == "testuser"
        user_repository_stub.get_user_by_email_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_user_rejects_repository_result_without_id(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        user_repository_stub.create_user = AsyncMock(
            spec=UserRepositoryInterface,
            return_value=User(username="testuser"),
        )

        with pytest.raises(AppException) as exc_info:
            await user_domain_service.create_user(
                username="testuser",
                email=None,
                password="ValidPass123!",
            )

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
