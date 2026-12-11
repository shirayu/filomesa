"""Tests for GetUserUseCase."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.user.get import (
    GetUserUseCase,
    GetUserUseCaseRequest,
    GetUserUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service, create_stub_user_domain_service
from tests.unit.stubs.user_repositories import StubLocalCredentialRepository, StubUserRepository


class TestGetUserUseCase:
    """Test cases for GetUserUseCase."""

    @pytest.fixture
    def stub_user_repository(self) -> StubUserRepository:
        """Stub user repository."""
        return StubUserRepository()

    @pytest.fixture
    def stub_user_domain_service(self, stub_user_repository: StubUserRepository) -> UserDomainService:
        """Stub user domain service."""
        password_service = create_stub_password_domain_service()
        return create_stub_user_domain_service(
            stub_user_repository,
            password_service,
            StubLocalCredentialRepository(stub_user_repository),
        )

    @pytest.fixture
    def use_case(self, stub_user_domain_service: UserDomainService) -> GetUserUseCase:
        """Create GetUserUseCase instance."""
        return GetUserUseCase(user_domain_service=stub_user_domain_service)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_user(self, user_id: uuid.UUID, sample_user_factory: Callable[..., User]) -> User:
        """Sample user."""
        return sample_user_factory(user_id=user_id)

    @pytest.mark.asyncio
    async def test_get_user_success(
        self,
        use_case: GetUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user retrieval."""
        # Setup - add user to stub repository
        stub_user_repository._users[user_id] = sample_user
        request = GetUserUseCaseRequest(user_id=user_id)

        # Execute
        result: GetUserUseCaseResponse = await use_case.execute(request)

        # Verify
        assert isinstance(result, GetUserUseCaseResponse)
        assert result.user.id == user_id
        assert result.user.username == "testuser"
        assert result.user.email == "test@example.com"
        assert result.user.role == UserRole.USER
        assert result.user.is_active is True

        # Verify repository was called
        assert stub_user_repository.get_user_by_id_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_get_user_not_found(self, use_case: GetUserUseCase, user_id: uuid.UUID) -> None:
        """Test user retrieval when user not found."""
        # Setup - do not add user to repository
        request = GetUserUseCaseRequest(user_id=user_id)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND
        assert "User not found" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_user_admin_role(
        self, use_case: GetUserUseCase, stub_user_repository: StubUserRepository, user_id: uuid.UUID
    ) -> None:
        """Test retrieval of admin user."""
        # Setup
        admin_user = User(
            id=user_id,
            username="adminuser",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        stub_user_repository._users[user_id] = admin_user
        request = GetUserUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.user.role == UserRole.ADMIN
        assert result.user.username == "adminuser"
        assert result.user.email == "admin@example.com"

    @pytest.mark.asyncio
    async def test_get_user_inactive_user(
        self, use_case: GetUserUseCase, stub_user_repository: StubUserRepository, user_id: uuid.UUID
    ) -> None:
        """Test retrieval of inactive user."""
        # Setup
        inactive_user = User(
            id=user_id,
            username="inactiveuser",
            email="inactive@example.com",
            role=UserRole.USER,
            is_active=False,
            created_at=datetime.now(UTC),
        )
        stub_user_repository._users[user_id] = inactive_user
        request = GetUserUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.user.is_active is False
        assert result.user.username == "inactiveuser"

    @pytest.mark.asyncio
    async def test_get_user_without_email(
        self, use_case: GetUserUseCase, stub_user_repository: StubUserRepository, user_id: uuid.UUID
    ) -> None:
        """Test retrieval of user without email."""
        # Setup
        user_no_email = User(
            id=user_id,
            username="noemailuser",
            email=None,
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        stub_user_repository._users[user_id] = user_no_email
        request = GetUserUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.user.email is None
        assert result.user.username == "noemailuser"

    @pytest.mark.asyncio
    async def test_get_user_domain_service_error_propagation(
        self,
        use_case: GetUserUseCase,
        stub_user_domain_service: UserDomainService,
        user_id: uuid.UUID,
    ) -> None:
        """Domain service errors must propagate unchanged."""
        error = RuntimeError("user repository unavailable")
        stub_user_domain_service.get_user_by_id = AsyncMock(
            spec=stub_user_domain_service.get_user_by_id,
            side_effect=error,
        )

        with pytest.raises(RuntimeError, match="user repository unavailable") as exc_info:
            await use_case.execute(GetUserUseCaseRequest(user_id=user_id))

        assert exc_info.value is error
        stub_user_domain_service.get_user_by_id.assert_awaited_once_with(user_id)

    @pytest.mark.asyncio
    async def test_get_user_with_different_user_ids(
        self, use_case: GetUserUseCase, stub_user_repository: StubUserRepository
    ) -> None:
        """Test retrieval with various user IDs."""
        # Test multiple different user IDs
        test_ids = [
            uuid.UUID("00000000-0000-0000-0000-000000000001"),
            uuid.UUID("11111111-1111-1111-1111-111111111111"),
            uuid.UUID("ffffffff-ffff-ffff-ffff-ffffffffffff"),
        ]

        for test_id in test_ids:
            # Setup
            test_user = User(
                id=test_id,
                username=f"user_{test_id}",
                email=f"user_{test_id}@example.com",
                role=UserRole.USER,
                is_active=True,
                created_at=datetime.now(UTC),
            )
            stub_user_repository._users[test_id] = test_user
            request = GetUserUseCaseRequest(user_id=test_id)

            # Execute
            result = await use_case.execute(request)

            # Verify
            assert result.user.id == test_id
            assert result.user.username == f"user_{test_id}"

    @pytest.mark.asyncio
    async def test_get_user_none_response_raises_not_found(
        self, use_case: GetUserUseCase, stub_user_repository: StubUserRepository
    ) -> None:
        """Test that None response from domain service raises NOT_FOUND."""
        # Setup
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000999")
        request = GetUserUseCaseRequest(user_id=user_id)
        # Do not add user to repository

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND
        assert "User not found" in str(exc_info.value)
        assert stub_user_repository.get_user_by_id_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_get_user_preserves_all_user_attributes(
        self, use_case: GetUserUseCase, stub_user_repository: StubUserRepository, user_id: uuid.UUID
    ) -> None:
        """Test that all user attributes are preserved in response."""
        # Setup
        created_time = datetime.now(UTC)
        detailed_user = User(
            id=user_id,
            username="detaileduser",
            email="detailed@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=created_time,
        )
        stub_user_repository._users[user_id] = detailed_user
        request = GetUserUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify all attributes
        assert result.user.id == user_id
        assert result.user.username == "detaileduser"
        assert result.user.email == "detailed@example.com"
        assert result.user.role == UserRole.ADMIN
        assert result.user.is_active is True
        assert result.user.created_at == created_time
