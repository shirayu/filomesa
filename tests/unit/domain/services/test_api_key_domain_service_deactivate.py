"""Tests for API Key Domain Service - Deactivation."""

import uuid

import pytest

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.other_services import StubEncryptionService
from tests.unit.stubs.user_repositories import StubUserRepository


class TestApiKeyDomainServiceDeactivate:
    """Test cases for deactivate_api_key method."""

    @pytest.fixture
    def api_key_repository_stub(self) -> StubApiKeyRepository:
        """Stub API key repository."""
        return StubApiKeyRepository()

    @pytest.fixture
    def user_repository_stub(self) -> StubUserRepository:
        """Stub UserRepositoryInterface for testing."""
        return StubUserRepository()

    @pytest.fixture
    def encryption_domain_service_stub(self) -> EncryptionDomainService:
        """Stub encryption domain service."""
        return EncryptionDomainService(StubEncryptionService())

    @pytest.fixture
    def api_key_domain_service(
        self,
        api_key_repository_stub: StubApiKeyRepository,
        user_repository_stub: StubUserRepository,
        encryption_domain_service_stub: EncryptionDomainService,
    ) -> ApiKeyDomainService:
        """ApiKeyDomainService instance with stubbed dependencies."""
        return ApiKeyDomainService(api_key_repository_stub, user_repository_stub, encryption_domain_service_stub)

    class TestDeactivateApiKey:
        """Test cases for deactivate_api_key method."""

        @pytest.mark.asyncio
        async def test_deactivate_api_key_not_found(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository_stub: StubApiKeyRepository,
        ) -> None:
            """When API key is missing deactivate should return False."""
            api_key_id = uuid.uuid4()
            user_id = uuid.uuid4()

            result = await api_key_domain_service.deactivate_api_key(api_key_id, user_id)

            assert result is False
            api_key_repository_stub.deactivate_api_key_calls.assert_not_called()
            api_key_repository_stub.deactivate_api_key_by_owner_calls.assert_not_called()

        @pytest.mark.asyncio
        async def test_deactivate_api_key_owner_mismatch(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository_stub: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Deactivation should fail when requester does not own the key."""
            api_key_id = sample_domain_api_key.id or uuid.uuid4()
            sample_domain_api_key.created_by = uuid.uuid4()
            api_key_repository_stub.add_api_key(sample_domain_api_key)

            result = await api_key_domain_service.deactivate_api_key(api_key_id, uuid.uuid4())

            assert result is False
            api_key_repository_stub.deactivate_api_key_calls.assert_not_called()
            api_key_repository_stub.deactivate_api_key_by_owner_calls.assert_not_called()

        @pytest.mark.asyncio
        async def test_deactivate_api_key_success(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository_stub: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Valid owner should trigger repository deactivation."""
            api_key_id = sample_domain_api_key.id or uuid.uuid4()
            api_key_repository_stub.add_api_key(sample_domain_api_key)

            result = await api_key_domain_service.deactivate_api_key(api_key_id, sample_domain_api_key.created_by)

            assert result is True
            api_key_repository_stub.deactivate_api_key_by_owner_calls.assert_called_once_with(
                sample_domain_api_key.created_by,
                api_key_id,
            )
