"""Tests for API Key Domain Service - Create and Validation."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.constants import ApiKeySettings
from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.infrastructure.database.models import UserRole
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.domain_services import create_stub_api_key_domain_service, create_stub_encryption_domain_service
from tests.unit.stubs.user_repositories import StubUserRepository


class TestApiKeyDomainServiceCreate:
    """Test cases for create_api_key and validation methods."""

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

    class TestCreateApiKey:
        """Test cases for create_api_key method."""

        @pytest.mark.asyncio
        async def test_create_api_key_success(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
            user_repository: StubUserRepository,
            sample_domain_api_key: DomainApiKey,
        ) -> None:
            """Create API key should orchestrate dependencies and return tuple."""
            user_id = sample_domain_api_key.created_by
            expires_at = sample_domain_api_key.expires_at

            result_plain, result_entity = await api_key_domain_service.create_api_key(
                name="  Key Name  ",
                scope=UserRole.USER,
                created_by=user_id,
                expires_at=expires_at,
                max_keys_per_user=5,
            )

            # Verify plain key format (stub generates "x" * length)
            assert len(str(result_plain)) == ApiKeySettings.KEY_LENGTH

            # Verify entity returned
            assert result_entity.name == "Key Name"
            assert result_entity.scope == UserRole.USER
            assert result_entity.created_by == user_id
            assert result_entity.expires_at == expires_at

            # Verify repository calls
            api_key_repository.count_api_keys_by_user_calls.assert_called_once_with(user_id)
            user_repository.add_user_api_key_calls.assert_called_once()

        @pytest.mark.asyncio
        async def test_create_api_key_limit_exceeded_raises_app_exception(
            self,
            api_key_domain_service: ApiKeyDomainService,
            api_key_repository: StubApiKeyRepository,
        ) -> None:
            """API key creation should fail when user already hit the limit."""
            user_id = uuid.uuid4()

            # Setup: Add keys up to the limit
            for _ in range(ApiKeySettings.MAX_KEYS_PER_USER):
                api_key = DomainApiKey(
                    id=uuid.uuid4(),
                    created_by=user_id,
                    name="Existing Key",
                    hashed_key=HashedApiKey.validate("hashed_value"),
                    scope=UserRole.USER,
                    is_active=True,
                    expires_at=None,
                    created_at=datetime.now(UTC),
                )
                api_key_repository.add_api_key(api_key)

            with pytest.raises(AppException) as exc_info:
                await api_key_domain_service.create_api_key(
                    name="Valid Name",
                    scope=UserRole.USER,
                    created_by=user_id,
                    expires_at=None,
                    max_keys_per_user=None,
                )

            assert exc_info.value.error_code is AuthErrorCode.API_KEY_LIMIT_EXCEEDED

    class TestValidationHelpers:
        """Tests for validation helper methods."""

        def test_validate_api_key_name_strips_whitespace(
            self,
            api_key_domain_service: ApiKeyDomainService,
        ) -> None:
            """_validate_api_key_name should strip surrounding whitespace."""
            result = api_key_domain_service._validate_api_key_name("  My Key  ")
            assert result == "My Key"

        def test_validate_api_key_name_empty_raises(
            self,
            api_key_domain_service: ApiKeyDomainService,
        ) -> None:
            """Empty names should map to API_KEY_NAME_REQUIRED."""
            with pytest.raises(AppException) as exc_info:
                api_key_domain_service._validate_api_key_name("   ")

            assert exc_info.value.error_code is AuthErrorCode.API_KEY_NAME_REQUIRED

        def test_validate_api_key_name_type_mismatch(
            self,
            api_key_domain_service: ApiKeyDomainService,
        ) -> None:
            """Non-string values should raise API_KEY_INVALID."""
            invalid_name = 123
            with pytest.raises(AppException) as exc_info:
                api_key_domain_service._validate_api_key_name(invalid_name)  # pyright: ignore[reportArgumentType] - invalid input regression

            assert exc_info.value.error_code is AuthErrorCode.API_KEY_INVALID

        def test_validate_user_key_limit_raises_app_exception(
            self,
            api_key_domain_service: ApiKeyDomainService,
        ) -> None:
            """ValueError from entity validation should map to API_KEY_LIMIT_EXCEEDED."""
            with pytest.raises(AppException) as exc_info:
                api_key_domain_service._validate_user_key_limit(
                    current_count=ApiKeySettings.MAX_KEYS_PER_USER,
                    max_keys=ApiKeySettings.MAX_KEYS_PER_USER,
                )

            assert exc_info.value.error_code is AuthErrorCode.API_KEY_LIMIT_EXCEEDED

        def test_ensure_hashed_key_none_raises(
            self,
            api_key_domain_service: ApiKeyDomainService,
        ) -> None:
            """None hashed key should raise API_KEY_INVALID."""
            with pytest.raises(AppException) as exc_info:
                api_key_domain_service._ensure_hashed_key(None)

            assert exc_info.value.error_code is AuthErrorCode.API_KEY_INVALID
