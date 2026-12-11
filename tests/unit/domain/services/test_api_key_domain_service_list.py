"""Tests for API Key Domain Service - Listing and Integration."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.other_services import StubEncryptionService
from tests.unit.stubs.user_repositories import StubUserRepository


class TestApiKeyDomainServiceList:
    """Test cases for list methods, encapsulation fixes, and integration tests."""

    @pytest.fixture
    def api_key_repository_stub(self) -> StubApiKeyRepository:
        """Stub API key repository."""
        return StubApiKeyRepository()

    @pytest.fixture
    def user_repository_stub(self) -> StubUserRepository:
        """Stub user repository."""
        return StubUserRepository()

    @pytest.fixture
    def encryption_service_stub(self) -> StubEncryptionService:
        """Stub encryption service implementation."""
        return StubEncryptionService()

    @pytest.fixture
    def encryption_domain_service_stub(self, encryption_service_stub: StubEncryptionService) -> EncryptionDomainService:
        """Encryption domain service backed by stub."""
        return EncryptionDomainService(encryption_service_stub)

    @pytest.fixture
    def api_key_domain_service(
        self,
        api_key_repository_stub: StubApiKeyRepository,
        user_repository_stub: StubUserRepository,
        encryption_domain_service_stub: EncryptionDomainService,
    ) -> ApiKeyDomainService:
        """ApiKeyDomainService instance with stubbed dependencies."""
        return ApiKeyDomainService(api_key_repository_stub, user_repository_stub, encryption_domain_service_stub)

    class TestListApiKeys:
        """Tests for list methods delegating to repository."""

        @pytest.mark.asyncio
        async def test_get_api_keys_by_user_with_usernames_delegates(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository_stub: StubApiKeyRepository,
        ):
            """Should delegate to repository for username joined user listing."""
            user_id = uuid.uuid4()

            result = await api_key_domain_service.get_api_keys_by_user_with_usernames(user_id, offset=0, limit=10)

            assert result == []
            api_key_repository_stub.list_api_keys_by_user_with_usernames_calls.assert_called_once_with(user_id, 0, 10)

        @pytest.mark.asyncio
        async def test_get_all_api_keys_with_usernames_delegates(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository_stub: StubApiKeyRepository,
        ):
            """Should delegate to repository for username joined admin listing."""
            result = await api_key_domain_service.get_all_api_keys_with_usernames(offset=5, limit=20)

            assert result == []
            api_key_repository_stub.list_all_api_keys_with_usernames_calls.assert_called_once_with(5, 20)

    class TestEncapsulationFix:
        """Test cases for proper encapsulation after refactoring."""

        @pytest.mark.asyncio
        async def test_uses_public_hash_method(
            self,
            api_key_domain_service: ApiKeyDomainService,
            encryption_service_stub: StubEncryptionService,
            api_key_repository_stub: StubApiKeyRepository,
        ):
            """Test that authenticate_api_key uses the public hash_api_key method."""
            provided_key = "test_api_key_1234567890123456"

            result = await api_key_domain_service.authenticate_api_key(provided_key)

            assert result is None
            encryption_service_stub.hash_api_key_calls.assert_called_once_with(provided_key)
            api_key_repository_stub.get_api_key_by_hash_calls.assert_called_once()

        def test_no_direct_private_access(self, api_key_domain_service: ApiKeyDomainService) -> None:
            """Test that there's no direct access to private encryption service methods."""
            assert not hasattr(api_key_domain_service, "_encryption_service")
            assert hasattr(api_key_domain_service, "_encryption")

    class TestIntegration:
        """Integration test cases."""

        @pytest.mark.asyncio
        async def test_authenticate_and_update_flow(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository_stub: StubApiKeyRepository,
            encryption_service_stub: StubEncryptionService,
            sample_domain_api_key: DomainApiKey,
        ):
            """Test complete authentication flow with last_used update."""
            provided_key = "integration_test_key_1234567890"
            hashed_key = HashedApiKey.validate(f"hashed_{provided_key}")

            sample_domain_api_key.hashed_key = hashed_key
            sample_domain_api_key.is_active = True
            sample_domain_api_key.expires_at = datetime.now(UTC) + timedelta(days=30)
            sample_domain_api_key.last_used_at = None
            api_key_repository_stub.add_api_key(sample_domain_api_key)

            result = await api_key_domain_service.authenticate_api_key(provided_key)

            assert result == sample_domain_api_key
            encryption_service_stub.hash_api_key_calls.assert_called_once_with(provided_key)
            api_key_repository_stub.get_api_key_by_hash_calls.assert_called_once_with(hashed_key)
            api_key_repository_stub.update_last_used_calls.assert_called_once_with(sample_domain_api_key.id)
            assert sample_domain_api_key.last_used_at is not None
