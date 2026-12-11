"""Tests for API Key Domain Service - Authentication."""

from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey, PlainApiKey
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.domain_services import create_stub_api_key_domain_service, create_stub_encryption_domain_service
from tests.unit.stubs.user_repositories import StubUserRepository


class TestApiKeyDomainServiceAuthenticate:
    """Test cases for authenticate_api_key method."""

    @pytest.fixture
    def api_key_repository(self) -> StubApiKeyRepository:
        """Stub API key repository."""
        return StubApiKeyRepository()

    @pytest.fixture
    def user_repository(self) -> StubUserRepository:
        """Stub user repository."""
        return StubUserRepository()

    @pytest.fixture
    def encryption_domain_service(self) -> EncryptionDomainService:
        """Stub encryption domain service."""
        return create_stub_encryption_domain_service()

    @pytest.fixture
    def api_key_domain_service(
        self,
        api_key_repository: StubApiKeyRepository,
        user_repository: StubUserRepository,
        encryption_domain_service: EncryptionDomainService,
    ) -> ApiKeyDomainService:
        """ApiKeyDomainService instance with stubbed dependencies."""
        return create_stub_api_key_domain_service(
            api_key_repository=api_key_repository,
            user_repository=user_repository,
            encryption_service=encryption_domain_service,
        )

    class TestAuthenticateApiKey:
        """Test cases for authenticate_api_key method."""

        @pytest.mark.asyncio
        async def test_authenticate_api_key_success(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Test successful API key authentication."""
            # Setup
            provided_key = "test_api_key_1234567890123456"
            plain_key = PlainApiKey.validate(provided_key)
            hashed_key = HashedApiKey.validate(f"hashed_{plain_key}")

            # Setup stub: Configure API key with expected hash
            sample_domain_api_key.hashed_key = hashed_key
            sample_domain_api_key.is_active = True
            sample_domain_api_key.expires_at = datetime.now(UTC) + timedelta(days=30)
            api_key_repository.add_api_key(sample_domain_api_key)

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify
            assert result == sample_domain_api_key
            api_key_repository.get_api_key_by_hash_calls.assert_called_once_with(hashed_key)
            api_key_repository.update_last_used_calls.assert_called_once_with(sample_domain_api_key.id)

        @pytest.mark.asyncio
        async def test_authenticate_api_key_invalid_format(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
        ) -> None:
            """Test API key authentication with invalid key format."""
            # Setup - use invalid key that will fail PlainApiKey.validate
            provided_key = "short"  # Invalid format

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify - should return None due to validation failure
            assert result is None
            # No further calls should be made since validation failed
            api_key_repository.get_api_key_by_hash_calls.assert_not_called()

        @pytest.mark.asyncio
        async def test_authenticate_api_key_not_found(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
        ) -> None:
            """Test API key authentication when key is not found."""
            # Setup
            provided_key = "test_api_key_1234567890123456"
            plain_key = PlainApiKey.validate(provided_key)
            hashed_key = HashedApiKey.validate(f"hashed_{plain_key}")

            # Don't add any API key to repository

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify
            assert result is None
            api_key_repository.get_api_key_by_hash_calls.assert_called_once_with(hashed_key)
            api_key_repository.update_last_used_calls.assert_not_called()

        @pytest.mark.asyncio
        async def test_authenticate_api_key_invalid_expired(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Test API key authentication with expired key."""
            # Setup
            provided_key = "test_api_key_1234567890123456"
            plain_key = PlainApiKey.validate(provided_key)
            hashed_key = HashedApiKey.validate(f"hashed_{plain_key}")

            # Set API key as expired
            sample_domain_api_key.hashed_key = hashed_key
            sample_domain_api_key.is_active = True
            sample_domain_api_key.expires_at = datetime.now(UTC) - timedelta(days=1)  # Expired
            api_key_repository.add_api_key(sample_domain_api_key)

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify
            assert result is None
            api_key_repository.update_last_used_calls.assert_not_called()

        @pytest.mark.asyncio
        async def test_authenticate_api_key_inactive(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Test API key authentication with inactive key."""
            # Setup
            provided_key = "test_api_key_1234567890123456"
            plain_key = PlainApiKey.validate(provided_key)
            hashed_key = HashedApiKey.validate(f"hashed_{plain_key}")

            # Set API key as inactive
            sample_domain_api_key.hashed_key = hashed_key
            sample_domain_api_key.is_active = False
            sample_domain_api_key.expires_at = datetime.now(UTC) + timedelta(days=30)
            api_key_repository.add_api_key(sample_domain_api_key)

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify
            assert result is None
            api_key_repository.update_last_used_calls.assert_not_called()

        @pytest.mark.asyncio
        async def test_authenticate_api_key_no_expiration(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Test API key authentication with no expiration date."""
            # Setup
            provided_key = "test_api_key_1234567890123456"
            plain_key = PlainApiKey.validate(provided_key)
            hashed_key = HashedApiKey.validate(f"hashed_{plain_key}")

            # Set API key with no expiration
            sample_domain_api_key.hashed_key = hashed_key
            sample_domain_api_key.is_active = True
            sample_domain_api_key.expires_at = None  # No expiration
            api_key_repository.add_api_key(sample_domain_api_key)

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify
            assert result == sample_domain_api_key
            api_key_repository.update_last_used_calls.assert_called_once_with(sample_domain_api_key.id)

        @pytest.mark.asyncio
        async def test_authenticate_api_key_none_id_error(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Test API key authentication when ID is None raises error."""
            # Setup
            provided_key = "test_api_key_1234567890123456"
            plain_key = PlainApiKey.validate(provided_key)
            hashed_key = HashedApiKey.validate(f"hashed_{plain_key}")

            # Set API key with None ID
            sample_domain_api_key.hashed_key = hashed_key
            sample_domain_api_key.is_active = True
            sample_domain_api_key.expires_at = datetime.now(UTC) + timedelta(days=30)
            sample_domain_api_key.id = None  # This should cause an error
            api_key_repository.add_api_key(sample_domain_api_key)

            # Execute & Verify
            with pytest.raises(AppException) as exc_info:
                await api_key_domain_service.authenticate_api_key(provided_key)

            assert exc_info.value.error_code == AuthErrorCode.API_KEY_INVALID
            assert "identifier" in (exc_info.value.message or "")

        @pytest.mark.asyncio
        async def test_authenticate_api_key_hash_api_key_exception(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
        ) -> None:
            """Test handling of PlainApiKey validation exception."""
            # Setup - this should trigger an AppException during PlainApiKey.validate
            provided_key = ""  # Empty key

            # Execute
            result = await api_key_domain_service.authenticate_api_key(provided_key)

            # Verify - should return None due to validation exception
            assert result is None
            api_key_repository.get_api_key_by_hash_calls.assert_not_called()
