"""Tests for Encryption Domain Service."""

import pytest

from filomesa.domain.constants import ApiKeySettings
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey, PlainApiKey
from tests.unit.stubs.other_services import StubEncryptionService


class TestEncryptionDomainService:
    """Test cases for EncryptionDomainService."""

    @pytest.fixture
    def encryption_service_stub(self) -> StubEncryptionService:
        """Stub encryption service implementation."""
        return StubEncryptionService()

    @pytest.fixture
    def encryption_domain_service(self, encryption_service_stub: StubEncryptionService) -> EncryptionDomainService:
        """EncryptionDomainService instance with stub encryption service."""
        return EncryptionDomainService(encryption_service_stub)

    class TestHashApiKey:
        """Test cases for hash_api_key method."""

        @pytest.mark.asyncio
        async def test_hash_api_key_success(
            self,
            encryption_domain_service: EncryptionDomainService,
            encryption_service_stub: StubEncryptionService,
        ) -> None:
            """Test successful API key hashing."""
            api_key = PlainApiKey.validate("valid_api_key_1234567890123456")

            result = encryption_domain_service.hash_api_key(api_key)

            assert result == HashedApiKey.validate(f"hashed_{api_key}")
            encryption_service_stub.hash_api_key_calls.assert_called_once_with(api_key)

        @pytest.mark.asyncio
        async def test_hash_api_key_valid_boundary_cases(
            self,
            encryption_domain_service: EncryptionDomainService,
            encryption_service_stub: StubEncryptionService,
        ) -> None:
            """Test API key hashing with boundary valid cases."""
            min_key = PlainApiKey.validate("1234567890123456")
            encryption_domain_service.hash_api_key(min_key)

            max_key = PlainApiKey.validate("a" * 128)
            encryption_domain_service.hash_api_key(max_key)

            assert encryption_service_stub.hash_api_key_calls.call_count == 2

        @pytest.mark.asyncio
        async def test_hash_api_key_valid_allowed_characters(
            self,
            encryption_domain_service: EncryptionDomainService,
            encryption_service_stub: StubEncryptionService,
        ) -> None:
            """Test API key hashing with all allowed characters."""
            api_key = PlainApiKey.validate("abcdefghijklmnopqrstuvwxyz123456")

            result = encryption_domain_service.hash_api_key(api_key)

            assert result == HashedApiKey.validate(f"hashed_{api_key}")
            encryption_service_stub.hash_api_key_calls.assert_called_once_with(api_key)

    class TestCreateApiKeyPair:
        """Test cases for create_api_key_pair method."""

        @pytest.mark.asyncio
        async def test_create_api_key_pair_success(
            self,
            encryption_domain_service: EncryptionDomainService,
            encryption_service_stub: StubEncryptionService,
        ) -> None:
            """Test successful API key pair creation."""
            plain_key, hashed_key = encryption_domain_service.create_api_key_pair(ApiKeySettings.KEY_LENGTH)

            assert isinstance(plain_key, PlainApiKey)
            assert isinstance(hashed_key, HashedApiKey)
            assert len(str(plain_key)) == ApiKeySettings.KEY_LENGTH
            encryption_service_stub.hash_api_key_calls.assert_called_once()
            encryption_service_stub.generate_secure_key_calls.assert_called_once_with(ApiKeySettings.KEY_LENGTH)

    class TestAuthenticateApiKey:
        """Test cases for authenticate_api_key method."""

        def test_authenticate_api_key_success(
            self,
            encryption_domain_service: EncryptionDomainService,
            encryption_service_stub: StubEncryptionService,
        ) -> None:
            """Provided hash that matches the key authenticates successfully."""
            provided_key = PlainApiKey.validate("valid_api_key_1234567890123456")
            stored_hash = HashedApiKey.validate(f"hashed_{provided_key}")

            result = encryption_domain_service.authenticate_api_key(provided_key, stored_hash)

            assert result is True
            encryption_service_stub.verify_api_key_calls.assert_called_once_with(provided_key, stored_hash)

        def test_authenticate_api_key_failure(
            self,
            encryption_domain_service: EncryptionDomainService,
            encryption_service_stub: StubEncryptionService,
        ) -> None:
            """Mismatched hashes fail authentication."""
            provided_key = PlainApiKey.validate("another_valid_api_key_1234567890")
            stored_hash = HashedApiKey.validate("hashed_different_value")

            result = encryption_domain_service.authenticate_api_key(provided_key, stored_hash)

            assert result is False
            encryption_service_stub.verify_api_key_calls.assert_called_once_with(provided_key, stored_hash)
