"""Tests for CreateUserUseCase."""

from datetime import UTC, datetime
from typing import Any

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.user.create import (
    CreateUserUseCase,
    CreateUserUseCaseRequest,
    CreateUserUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.stubs.user_repositories import StubUserRepository


class TestCreateUserUseCase:
    """Test cases for CreateUserUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def user_repository(self, uow: StubUnitOfWork) -> StubUserRepository:
        """Stub user repository from UoW."""
        return uow.user

    @pytest.fixture
    def password_service(self):
        """Stub password service."""
        return create_stub_password_domain_service()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork, password_service: Any) -> CreateUserUseCase:
        """Create CreateUserUseCase instance."""
        return CreateUserUseCase(unit_of_work=uow, password_service=password_service)

    @pytest.mark.asyncio
    async def test_create_user_success(
        self,
        use_case: CreateUserUseCase,
        user_repository: StubUserRepository,
    ) -> None:
        """Test successful user creation."""
        # Setup
        request = CreateUserUseCaseRequest(
            username="testuser",
            email="test@example.com",
            password="ValidPassword123!",
            role=UserRole.USER,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, CreateUserUseCaseResponse)
        assert result.user.username == "testuser"
        assert result.user.email == "test@example.com"
        assert result.user.role == UserRole.USER
        assert result.user.is_active is True

        # Verify user was created in repository
        created_user = await user_repository.get_user_by_username("testuser")
        assert created_user is not None
        assert created_user.username == "testuser"

    @pytest.mark.asyncio
    async def test_create_user_success_without_email(
        self,
        use_case: CreateUserUseCase,
        user_repository: StubUserRepository,
    ) -> None:
        """Test successful user creation without email."""
        # Setup
        request = CreateUserUseCaseRequest(
            username="testuser",
            email=None,
            password="ValidPassword123!",
            role=UserRole.USER,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.user.email is None
        created_user = await user_repository.get_user_by_username("testuser")
        assert created_user is not None
        assert created_user.email is None

    @pytest.mark.asyncio
    async def test_create_user_persists_expiration(
        self,
        use_case: CreateUserUseCase,
        user_repository: StubUserRepository,
    ) -> None:
        expiration = datetime(2030, 1, 1, tzinfo=UTC)

        result = await use_case.execute(
            CreateUserUseCaseRequest(
                username="expiringuser",
                email=None,
                password="ValidPassword123!",
                role=UserRole.USER,
                expires_at=expiration,
            )
        )

        assert result.user.expires_at == expiration
        assert result.user.id is not None
        persisted = await user_repository.get_user_by_id(result.user.id)
        assert persisted is not None
        assert persisted.expires_at == expiration

    @pytest.mark.asyncio
    async def test_create_user_username_already_exists(
        self, use_case: CreateUserUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test user creation with existing username."""
        # Setup - Create user with same username
        await user_repository.create_user(
            username="testuser",
            email="existing@example.com",
            role=UserRole.USER,
        )

        request = CreateUserUseCaseRequest(
            username="testuser",
            email="test@example.com",
            password="ValidPassword123!",
            role=UserRole.USER,
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.USER_ALREADY_EXISTS

    @pytest.mark.asyncio
    async def test_create_user_email_already_exists(
        self, use_case: CreateUserUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test user creation with existing email."""
        # Setup - Create user with same email
        await user_repository.create_user(
            username="existinguser",
            email="test@example.com",
            role=UserRole.USER,
        )

        request = CreateUserUseCaseRequest(
            username="testuser",
            email="test@example.com",
            password="ValidPassword123!",
            role=UserRole.USER,
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.EMAIL_ALREADY_EXISTS

    @pytest.mark.asyncio
    async def test_create_admin_user(
        self,
        use_case: CreateUserUseCase,
        user_repository: StubUserRepository,
    ) -> None:
        """Test admin user creation."""
        # Setup
        request = CreateUserUseCaseRequest(
            username="adminuser",
            email="admin@example.com",
            password="ValidPassword123!",
            role=UserRole.ADMIN,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.user.role == UserRole.ADMIN
        created_user = await user_repository.get_user_by_username("adminuser")
        assert created_user is not None
        assert created_user.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_create_user_commits_transaction(
        self,
        use_case: CreateUserUseCase,
        user_repository: StubUserRepository,
    ) -> None:
        """Test that UseCase commits transaction after successful creation."""
        # Setup
        request = CreateUserUseCaseRequest(
            username="testuser",
            email="test@example.com",
            password="ValidPassword123!",
            role=UserRole.USER,
        )

        # Execute
        await use_case.execute(request)

        # Verify that commit was called by checking data persistence
        created_user = await user_repository.get_user_by_username("testuser")
        assert created_user is not None
