"""Tests for ListApiKeysUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.api_key.list import (
    ListApiKeysUseCase,
    ListApiKeysUseCaseRequest,
    ListApiKeysUseCaseResponse,
)
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.domain_services import create_stub_api_key_domain_service
from tests.unit.stubs.user_repositories import StubUserRepository


class TestListApiKeysUseCase:
    """Test cases for ListApiKeysUseCase."""

    @pytest.fixture
    def stub_user_repository(self) -> StubUserRepository:
        """Stub user repository."""
        return StubUserRepository()

    @pytest.fixture
    def stub_api_key_repository(self) -> StubApiKeyRepository:
        """Stub API key repository."""
        return StubApiKeyRepository()

    @pytest.fixture
    def stub_api_key_domain_service(
        self,
        stub_api_key_repository: StubApiKeyRepository,
        stub_user_repository: StubUserRepository,
    ) -> ApiKeyDomainService:
        """Stub API key domain service."""
        return create_stub_api_key_domain_service(stub_api_key_repository, stub_user_repository)

    @pytest.fixture
    def use_case(self, stub_api_key_domain_service: ApiKeyDomainService) -> ListApiKeysUseCase:
        """Create ListApiKeysUseCase instance."""
        return ListApiKeysUseCase(api_key_domain_service=stub_api_key_domain_service)

    @pytest.fixture
    def sample_user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_api_keys(self, sample_user_id: uuid.UUID) -> list[ApiKey]:
        """Sample API keys list."""
        return [
            ApiKey(
                id=uuid.uuid4(),
                name="API Key 1",
                scope=UserRole.USER,
                hashed_key=HashedApiKey.validate("hashed_key_1"),
                is_active=True,
                last_used_at=None,
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=sample_user_id,
            ),
            ApiKey(
                id=uuid.uuid4(),
                name="API Key 2",
                scope=UserRole.USER,
                hashed_key=HashedApiKey.validate("hashed_key_2"),
                is_active=False,
                last_used_at=datetime.now(UTC),
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=sample_user_id,
            ),
        ]

    @pytest.mark.asyncio
    async def test_list_api_keys_for_user_success(
        self,
        use_case: ListApiKeysUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        sample_user_id: uuid.UUID,
        sample_api_keys: list[ApiKey],
    ) -> None:
        """Test successful API keys listing for specific user."""
        # Setup - add API keys to repository
        for api_key in sample_api_keys:
            stub_api_key_repository.add_api_key(api_key)

        request = ListApiKeysUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.USER,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, ListApiKeysUseCaseResponse)
        assert len(result.items) == 2
        assert result.items[0].api_key.name == "API Key 1"
        assert result.items[1].api_key.name == "API Key 2"
        assert result.items[0].api_key.created_by == sample_user_id

        # Verify repository was called
        assert stub_api_key_repository.list_api_keys_by_user_with_usernames_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_list_api_keys_empty_result(
        self,
        use_case: ListApiKeysUseCase,
        sample_user_id: uuid.UUID,
    ) -> None:
        """Test API keys listing with empty result."""
        # Setup - do not add any API keys
        request = ListApiKeysUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.USER,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, ListApiKeysUseCaseResponse)
        assert len(result.items) == 0
        assert isinstance(result.items, list)

    @pytest.mark.asyncio
    async def test_list_all_api_keys_admin_success(
        self,
        use_case: ListApiKeysUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        sample_api_keys: list[ApiKey],
    ) -> None:
        """Test successful all API keys listing by admin."""
        # Setup - add API keys to repository
        for api_key in sample_api_keys:
            stub_api_key_repository.add_api_key(api_key)

        request = ListApiKeysUseCaseRequest(
            user_id=None,  # No user filter - get all keys
            user_role=UserRole.ADMIN,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.items) == 2
        assert stub_api_key_repository.list_all_api_keys_with_usernames_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_list_all_api_keys_insufficient_privileges(self, use_case: ListApiKeysUseCase) -> None:
        """Test all API keys listing forbidden for regular user."""
        # Setup
        request = ListApiKeysUseCaseRequest(
            user_id=None,  # Trying to get all keys
            user_role=UserRole.USER,  # But not admin
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == AuthErrorCode.API_KEY_SCOPE_INVALID
        assert "Admin access required" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_list_api_keys_admin_can_list_user_keys(
        self,
        use_case: ListApiKeysUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        sample_user_id: uuid.UUID,
        sample_api_keys: list[ApiKey],
    ) -> None:
        """Test that admin can list specific user's API keys."""
        # Setup - add API keys to repository
        for api_key in sample_api_keys:
            stub_api_key_repository.add_api_key(api_key)

        request = ListApiKeysUseCaseRequest(
            user_id=sample_user_id,  # Specific user
            user_role=UserRole.ADMIN,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.items) == 2
        assert stub_api_key_repository.list_api_keys_by_user_with_usernames_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_list_api_keys_mixed_user_roles_in_result(
        self,
        use_case: ListApiKeysUseCase,
        stub_api_key_repository: StubApiKeyRepository,
    ) -> None:
        """Test listing API keys with mixed user roles in result."""
        # Setup - admin listing all keys
        request = ListApiKeysUseCaseRequest(
            user_id=None,
            user_role=UserRole.ADMIN,
        )

        mixed_api_keys = [
            ApiKey(
                id=uuid.uuid4(),
                name="User API Key",
                scope=UserRole.USER,
                hashed_key=HashedApiKey.validate("hashed_key_user"),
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
                hashed_key=HashedApiKey.validate("hashed_key_admin"),
                is_active=True,
                last_used_at=None,
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            ),
        ]

        for api_key in mixed_api_keys:
            stub_api_key_repository.add_api_key(api_key)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.items) == 2
        assert stub_api_key_repository.list_all_api_keys_with_usernames_calls.call_count == 1
        user_key = next(item.api_key for item in result.items if item.api_key.scope == UserRole.USER)
        admin_key = next(item.api_key for item in result.items if item.api_key.scope == UserRole.ADMIN)

        assert user_key.name == "User API Key"
        assert admin_key.name == "Admin API Key"

    @pytest.mark.asyncio
    async def test_list_api_keys_with_different_scopes(
        self,
        use_case: ListApiKeysUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        sample_user_id: uuid.UUID,
    ) -> None:
        """Test listing API keys with different scopes."""
        # Setup
        request = ListApiKeysUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.USER,
        )

        api_keys_different_scopes = [
            ApiKey(
                id=uuid.uuid4(),
                name="User Scope Key",
                scope=UserRole.USER,
                hashed_key=HashedApiKey.validate("hashed_key_user_scope"),
                is_active=True,
                last_used_at=None,
                expires_at=None,
                created_at=datetime.now(UTC),
                created_by=sample_user_id,
            ),
        ]

        for api_key in api_keys_different_scopes:
            stub_api_key_repository.add_api_key(api_key)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.items) == 1
        assert result.items[0].api_key.scope == UserRole.USER
        assert result.items[0].api_key.name == "User Scope Key"
        assert result.items[0].created_by_username is None
