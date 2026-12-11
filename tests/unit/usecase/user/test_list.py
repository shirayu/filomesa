"""Tests for ListUsersUseCase."""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.user.list import (
    ListUsersUseCase,
    ListUsersUseCaseRequest,
    ListUsersUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service, create_stub_user_domain_service
from tests.unit.stubs.user_repositories import StubLocalCredentialRepository, StubUserRepository


class TestListUsersUseCase:
    """Test cases for ListUsersUseCase."""

    @pytest.fixture
    def user_repository(self) -> StubUserRepository:
        """Stub user repository."""
        return StubUserRepository()

    @pytest.fixture
    def user_domain_service(self, user_repository: StubUserRepository):
        """Stub user domain service."""
        password_service = create_stub_password_domain_service()
        return create_stub_user_domain_service(
            user_repository,
            password_service,
            StubLocalCredentialRepository(user_repository),
        )

    @pytest.fixture
    def use_case(self, user_domain_service: Any) -> ListUsersUseCase:
        """Create ListUsersUseCase instance."""
        return ListUsersUseCase(user_domain_service=user_domain_service)

    @pytest.fixture
    def sample_users(self) -> list[User]:
        """Sample users list."""
        users: list[User] = []
        for i in range(3):
            user = User(
                id=uuid.UUID(f"00000000-0000-0000-0000-00000000000{i + 1}"),
                username=f"user{i + 1}",
                email=f"user{i + 1}@example.com",
                role=UserRole.USER if i < 2 else UserRole.ADMIN,
                is_active=True,
                created_at=datetime.now(UTC),
            )
            users.append(user)
        return users

    @pytest.mark.asyncio
    async def test_list_users_success(
        self, use_case: ListUsersUseCase, user_repository: StubUserRepository, sample_users: list[User]
    ) -> None:
        """Test successful user listing."""
        # Setup - Create users in repository
        for user in sample_users:
            await user_repository.create_user(
                username=user.username,
                email=user.email,
                role=user.role,
            )
        request = ListUsersUseCaseRequest(page=0, limit=10)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, ListUsersUseCaseResponse)
        assert len(result.users) == 3
        assert result.total == 3
        assert result.page == 0
        assert result.limit == 10
        assert result.total_pages == 1

        # Verify first user
        first_user = result.users[0]
        assert isinstance(first_user, User)
        assert first_user.username == "user1"
        assert first_user.email == "user1@example.com"
        assert first_user.role == UserRole.USER

    @pytest.mark.asyncio
    async def test_list_users_with_pagination(
        self, use_case: ListUsersUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test user listing with pagination."""
        # Setup - Create 5 users
        for i in range(5):
            await user_repository.create_user(
                username=f"user{i + 1}",
                email=f"user{i + 1}@example.com",
                role=UserRole.USER,
            )

        # Setup - page 1, limit 2
        request = ListUsersUseCaseRequest(page=1, limit=2)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.users) == 2
        assert result.total == 5
        assert result.page == 1
        assert result.limit == 2
        assert result.total_pages == 3  # (5 + 2 - 1) // 2

    @pytest.mark.asyncio
    async def test_list_users_empty_result(
        self, use_case: ListUsersUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test user listing with empty result."""
        # Setup
        request = ListUsersUseCaseRequest(page=0, limit=10)
        # Stub: users created in repository = []
        # Stub: count from repository = 0

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.users) == 0
        assert result.total == 0
        assert result.page == 0
        assert result.limit == 10
        assert result.total_pages == 0

    @pytest.mark.asyncio
    async def test_list_users_large_page_number(
        self, use_case: ListUsersUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test user listing with large page number."""
        # Setup - Create 15 users
        for i in range(15):
            await user_repository.create_user(
                username=f"user{i + 1}",
                email=f"user{i + 1}@example.com",
                role=UserRole.USER,
            )

        # Setup
        request = ListUsersUseCaseRequest(page=5, limit=10)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.users) == 0
        assert result.total == 15
        assert result.page == 5
        assert result.limit == 10
        assert result.total_pages == 2  # (15 + 10 - 1) // 10

    @pytest.mark.asyncio
    async def test_list_users_mixed_roles(
        self, use_case: ListUsersUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test user listing with mixed user roles."""
        # Setup - Create users with different roles
        await user_repository.create_user(
            username="user1",
            email="user1@example.com",
            role=UserRole.USER,
        )
        await user_repository.create_user(
            username="user2",
            email="user2@example.com",
            role=UserRole.USER,
        )
        await user_repository.create_user(
            username="admin1",
            email="admin1@example.com",
            role=UserRole.ADMIN,
        )

        request = ListUsersUseCaseRequest(page=0, limit=10)

        # Execute
        result = await use_case.execute(request)

        # Verify roles
        user_roles = [user.role for user in result.users]
        assert UserRole.USER in user_roles
        assert UserRole.ADMIN in user_roles

    @pytest.mark.asyncio
    async def test_list_users_total_pages_calculation(
        self, use_case: ListUsersUseCase, user_repository: StubUserRepository
    ) -> None:
        """Test total pages calculation in various scenarios."""
        request = ListUsersUseCaseRequest(page=0, limit=3)

        # Test cases: (total_users, expected_pages)
        test_cases = [
            (0, 0),
            (1, 1),
            (3, 1),
            (4, 2),
            (6, 2),
            (7, 3),
            (9, 3),
            (10, 4),
        ]

        for total_users, expected_pages in test_cases:
            # Clear repository and create exact number of users
            user_repository._users.clear()
            for i in range(total_users):
                await user_repository.create_user(
                    username=f"user{i + 1}",
                    email=f"user{i + 1}@example.com",
                    role=UserRole.USER,
                )

            result = await use_case.execute(request)
            assert result.total_pages == expected_pages, f"Failed for {total_users} users"

    @pytest.mark.asyncio
    async def test_list_users_repository_error_propagation(
        self, use_case: ListUsersUseCase, user_domain_service: Any
    ) -> None:
        """A list failure must propagate before the count operation runs."""
        error = RuntimeError("user repository unavailable")
        user_domain_service.list_users = AsyncMock(
            spec=user_domain_service.list_users,
            side_effect=error,
        )
        user_domain_service.count_users = AsyncMock(spec=user_domain_service.count_users)

        with pytest.raises(RuntimeError, match="user repository unavailable") as exc_info:
            await use_case.execute(ListUsersUseCaseRequest(page=2, limit=5))

        assert exc_info.value is error
        user_domain_service.list_users.assert_awaited_once_with(offset=10, limit=5)
        user_domain_service.count_users.assert_not_awaited()

    @pytest.mark.parametrize(
        ("page", "limit"),
        [
            (-1, 10),
            (0, 0),
            (0, -1),
            (0, UserSettings.MAX_USERS_PER_PAGE + 1),
        ],
    )
    def test_list_users_request_rejects_invalid_pagination(self, page: int, limit: int) -> None:
        """Invalid page/limit must not construct a request usable by any caller."""
        with pytest.raises(ValidationError):
            ListUsersUseCaseRequest(page=page, limit=limit)

    def test_list_users_request_accepts_max_limit(self) -> None:
        request = ListUsersUseCaseRequest(page=0, limit=UserSettings.MAX_USERS_PER_PAGE)
        assert request.limit == UserSettings.MAX_USERS_PER_PAGE
