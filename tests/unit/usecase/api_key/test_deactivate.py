"""Tests for DeactivateApiKeyUseCase."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.api_key.deactivate import (
    DeactivateApiKeyUseCase,
    DeactivateApiKeyUseCaseRequest,
    DeactivateApiKeyUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_encryption_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestDeactivateApiKeyUseCase:
    """Test cases for DeactivateApiKeyUseCase."""

    @pytest.fixture
    def stub_uow(self) -> StubUnitOfWork:
        """Stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def encryption_domain_service(self) -> EncryptionDomainService:
        """Stub encryption domain service."""
        return create_stub_encryption_domain_service()

    @pytest.fixture
    def use_case(
        self,
        stub_uow: StubUnitOfWork,
        encryption_domain_service: EncryptionDomainService,
    ) -> DeactivateApiKeyUseCase:
        """Create DeactivateApiKeyUseCase instance."""
        return DeactivateApiKeyUseCase(unit_of_work=stub_uow, encryption_service=encryption_domain_service)

    @pytest.fixture
    def sample_user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_api_key_id(self) -> uuid.UUID:
        """Sample API key ID."""
        return uuid.uuid4()

    @pytest.fixture
    def sample_user(
        self,
        sample_user_id: uuid.UUID,
        stub_uow: StubUnitOfWork,
        sample_user_factory: Callable[..., User],
    ) -> User:
        """Sample user in repository."""
        stub_user_repository = stub_uow.user
        user = sample_user_factory(user_id=sample_user_id)
        stub_user_repository._users[sample_user_id] = user
        return user

    @pytest.fixture
    def sample_api_key(
        self,
        sample_api_key_id: uuid.UUID,
        sample_user_id: uuid.UUID,
        stub_uow: StubUnitOfWork,
    ) -> ApiKey:
        """Sample API key in repository."""
        stub_api_key_repository = stub_uow.api_key
        api_key = ApiKey(
            id=sample_api_key_id,
            name="Test API Key",
            scope=UserRole.USER,
            hashed_key=HashedApiKey.validate("hashed_key_123"),
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=datetime.now(UTC),
            created_by=sample_user_id,
        )
        stub_api_key_repository._api_keys[sample_api_key_id] = api_key
        hashed_key = api_key.hashed_key
        assert hashed_key is not None
        stub_api_key_repository._api_keys_by_hash[hashed_key] = api_key
        return api_key

    @pytest.mark.asyncio
    async def test_deactivate_api_key_success(
        self,
        use_case: DeactivateApiKeyUseCase,
        stub_uow: StubUnitOfWork,
        sample_user_id: uuid.UUID,
        sample_api_key_id: uuid.UUID,
        sample_user: User,
        sample_api_key: ApiKey,
    ) -> None:
        """Test successful API key deactivation."""
        stub_api_key_repository = stub_uow.api_key
        # Setup
        request = DeactivateApiKeyUseCaseRequest(
            api_key_id=sample_api_key_id,
            user_id=sample_user_id,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, DeactivateApiKeyUseCaseResponse)
        assert result.success is True
        assert result.message == "API key deactivated successfully"
        assert result.deactivated_key_id == sample_api_key_id

        # Verify repository was called
        assert stub_api_key_repository.deactivate_api_key_by_owner_calls.call_count == 1

        # Verify API key is now inactive
        deactivated_key = stub_api_key_repository._api_keys.get(sample_api_key_id)
        assert deactivated_key is not None
        assert deactivated_key.is_active is False
        stub_uow.assert_committed()

    @pytest.mark.asyncio
    async def test_deactivate_api_key_not_found(
        self,
        use_case: DeactivateApiKeyUseCase,
        sample_user_id: uuid.UUID,
        sample_api_key_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test API key deactivation when key not found."""
        # Setup - do not add API key to repository
        request = DeactivateApiKeyUseCaseRequest(
            api_key_id=sample_api_key_id,
            user_id=sample_user_id,
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == AuthErrorCode.API_KEY_NOT_FOUND
        assert "API key not found or access denied" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_deactivate_api_key_user_id_missing(
        self, use_case: DeactivateApiKeyUseCase, sample_api_key_id: uuid.UUID
    ) -> None:
        """Test API key deactivation with missing user ID."""
        # Create a mock request that bypasses Pydantic validation to test use case logic
        from unittest.mock import Mock

        mock_request = Mock(spec=["api_key_id", "user_id"])
        mock_request.api_key_id = sample_api_key_id
        mock_request.user_id = None  # Missing user ID

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(mock_request)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        assert "User ID is required" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_deactivate_api_key_access_denied(
        self,
        use_case: DeactivateApiKeyUseCase,
        stub_uow: StubUnitOfWork,
        sample_api_key_id: uuid.UUID,
        sample_api_key: ApiKey,
    ) -> None:
        """Test API key deactivation access denied (different user)."""
        # Setup
        wrong_user_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
        wrong_user = User(
            id=wrong_user_id,
            username="wronguser",
            email="wrong@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        stub_uow.user._users[wrong_user_id] = wrong_user

        request = DeactivateApiKeyUseCaseRequest(
            api_key_id=sample_api_key_id,
            user_id=wrong_user_id,
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == AuthErrorCode.API_KEY_NOT_FOUND

    @pytest.mark.asyncio
    async def test_deactivate_api_key_with_different_api_key_ids(
        self,
        use_case: DeactivateApiKeyUseCase,
        stub_uow: StubUnitOfWork,
        sample_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test deactivating different API keys."""
        stub_api_key_repository = stub_uow.api_key
        # Setup
        api_key_id_1 = uuid.uuid4()
        api_key_id_2 = uuid.uuid4()

        api_key_1 = ApiKey(
            id=api_key_id_1,
            name="API Key 1",
            scope=UserRole.USER,
            hashed_key=HashedApiKey.validate("hashed_key_1"),
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=datetime.now(UTC),
            created_by=sample_user_id,
        )
        api_key_2 = ApiKey(
            id=api_key_id_2,
            name="API Key 2",
            scope=UserRole.USER,
            hashed_key=HashedApiKey.validate("hashed_key_2"),
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=datetime.now(UTC),
            created_by=sample_user_id,
        )

        stub_api_key_repository._api_keys[api_key_id_1] = api_key_1
        stub_api_key_repository._api_keys[api_key_id_2] = api_key_2

        request1 = DeactivateApiKeyUseCaseRequest(
            api_key_id=api_key_id_1,
            user_id=sample_user_id,
        )
        request2 = DeactivateApiKeyUseCaseRequest(
            api_key_id=api_key_id_2,
            user_id=sample_user_id,
        )

        # Execute
        result1 = await use_case.execute(request1)
        result2 = await use_case.execute(request2)

        # Verify
        assert result1.deactivated_key_id == api_key_id_1
        assert result2.deactivated_key_id == api_key_id_2
        assert stub_api_key_repository.deactivate_api_key_by_owner_calls.call_count == 2

    @pytest.mark.asyncio
    async def test_deactivate_api_key_invalid_uuid_types(self, use_case: DeactivateApiKeyUseCase) -> None:
        """Test UseCase handles UUID types correctly."""
        # Test with ApiKeyId type (which should be UUID-compatible)
        api_key_id = uuid.uuid4()
        user_id = uuid.uuid4()

        request = DeactivateApiKeyUseCaseRequest(
            api_key_id=api_key_id,
            user_id=user_id,
        )

        # Should not raise type errors
        assert isinstance(request.api_key_id, uuid.UUID)
        assert isinstance(request.user_id, uuid.UUID)
