"""Tests for API key listing endpoints."""

import inspect
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi.params import Depends as DependsParam

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.api_key_management import list_all_api_keys, list_api_keys
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.usecase.api_key import ListApiKeyItem, ListApiKeysUseCaseResponse
from filomesa.usecase.auth.get_current_user import AuthMethod


def _auth_context(user: User, *, effective_role: UserRole | None = None) -> CurrentAuthContext:
    return CurrentAuthContext(
        user=user,
        auth_method=AuthMethod.SESSION,
        token_source=AuthTokenSource.HEADER,
        effective_role=effective_role or user.role,
    )


class TestListApiKeys:
    """Test cases for list API keys endpoint."""

    @pytest.fixture
    def mock_list_usecase(self) -> AsyncMock:
        """Mock ListApiKeysUseCase."""
        return AsyncMock()

    @pytest.fixture
    def sample_api_keys(self) -> list[ApiKey]:
        """Sample API keys list."""
        return [
            ApiKey(
                id=uuid.uuid4(),
                name="API Key 1",
                scope=UserRole.USER,
                is_active=True,
                last_used_at=None,
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            ),
            ApiKey(
                id=uuid.uuid4(),
                name="API Key 2",
                scope=UserRole.USER,
                is_active=False,
                last_used_at=datetime.now(UTC),
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            ),
        ]

    @pytest.mark.asyncio
    async def test_list_api_keys_success(
        self,
        mock_list_usecase: AsyncMock,
        sample_user: User,
        sample_api_keys: list[ApiKey],
    ) -> None:
        """Test successful API keys listing."""
        response_items = [
            ListApiKeyItem(api_key=sample_api_keys[0], created_by_username="testuser"),
            ListApiKeyItem(api_key=sample_api_keys[1], created_by_username="testuser"),
        ]
        mock_list_usecase.execute.return_value = ListApiKeysUseCaseResponse(items=response_items)

        result = await list_api_keys(
            offset=0, limit=100, current_auth=_auth_context(sample_user), usecase=mock_list_usecase
        )

        assert len(result.api_keys) == 2
        assert result.api_keys[0].name == "API Key 1"
        assert result.api_keys[1].name == "API Key 2"
        mock_list_usecase.execute.assert_awaited_once()
        request = mock_list_usecase.execute.await_args[0][0]
        assert request.user_id == sample_user.id
        assert request.user_role == UserRole.USER
        assert request.offset == 0
        assert request.limit == 100

    @pytest.mark.asyncio
    async def test_list_api_keys_service_unavailable(self, sample_user: User, mock_list_usecase: AsyncMock) -> None:
        """Test API keys listing when service is unavailable."""
        mock_list_usecase.execute.side_effect = Exception("Service unavailable")

        with pytest.raises(Exception) as exc_info:
            await list_api_keys(offset=0, limit=100, current_auth=_auth_context(sample_user), usecase=mock_list_usecase)

        assert "Service unavailable" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_list_api_keys_empty_list(self, mock_list_usecase: AsyncMock, sample_user: User) -> None:
        """Test API keys listing with empty result."""
        mock_list_usecase.execute.return_value = ListApiKeysUseCaseResponse(items=[])

        result = await list_api_keys(
            offset=0, limit=100, current_auth=_auth_context(sample_user), usecase=mock_list_usecase
        )

        assert len(result.api_keys) == 0
        assert isinstance(result.api_keys, list)
        mock_list_usecase.execute.assert_awaited_once()


class TestListAllApiKeys:
    """Test cases for list all API keys endpoint (admin only)."""

    @pytest.fixture
    def mock_list_usecase(self) -> AsyncMock:
        """Mock ListApiKeysUseCase."""
        return AsyncMock()

    @pytest.fixture
    def admin_user(self) -> User:
        """Sample admin user for testing."""
        return User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )

    @pytest.fixture
    def regular_user(self) -> User:
        """Sample regular user for testing."""
        return User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
        )

    @pytest.fixture
    def all_api_keys(self) -> list[ApiKey]:
        """Sample all API keys list."""
        return [
            ApiKey(
                id=uuid.uuid4(),
                name="User API Key",
                scope=UserRole.USER,
                is_active=True,
                last_used_at=None,
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            ),
            ApiKey(
                id=uuid.uuid4(),
                name="Admin API Key",
                scope=UserRole.ADMIN,
                is_active=True,
                last_used_at=None,
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            ),
        ]

    def test_list_all_api_keys_requires_admin_access_control(self) -> None:
        """The all-keys endpoint must wire the admin-only access dependency."""
        parameter = inspect.signature(list_all_api_keys).parameters["current_admin"]

        assert isinstance(parameter.default, DependsParam)
        assert isinstance(parameter.default.dependency, AccessControl)
        assert parameter.default.dependency.permit == {UserRole.ADMIN}

    @pytest.mark.asyncio
    async def test_list_all_api_keys_success_admin(
        self,
        mock_list_usecase: AsyncMock,
        admin_user: User,
        all_api_keys: list[ApiKey],
    ) -> None:
        """Test successful all API keys listing by admin."""
        response_items = [
            ListApiKeyItem(api_key=all_api_keys[0], created_by_username="testuser"),
            ListApiKeyItem(api_key=all_api_keys[1], created_by_username="admin"),
        ]
        mock_list_usecase.execute.return_value = ListApiKeysUseCaseResponse(items=response_items)

        result = await list_all_api_keys(
            offset=0,
            limit=100,
            current_admin=admin_user,
            current_auth=_auth_context(admin_user),
            usecase=mock_list_usecase,
        )

        assert len(result.api_keys) == 2
        mock_list_usecase.execute.assert_awaited_once()
        request = mock_list_usecase.execute.await_args[0][0]
        assert request.user_id is None
        assert request.user_role == UserRole.ADMIN
        assert request.offset == 0
        assert request.limit == 100

    @pytest.mark.asyncio
    async def test_list_all_api_keys_service_unavailable(self, admin_user: User, mock_list_usecase: AsyncMock) -> None:
        """Test all API keys listing when service is unavailable."""
        mock_list_usecase.execute.side_effect = Exception("Service unavailable")

        with pytest.raises(Exception) as exc_info:
            await list_all_api_keys(
                offset=0,
                limit=100,
                current_admin=admin_user,
                current_auth=_auth_context(admin_user),
                usecase=mock_list_usecase,
            )

        assert "Service unavailable" in str(exc_info.value)
