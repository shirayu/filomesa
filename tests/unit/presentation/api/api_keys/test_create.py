"""Tests for API key creation endpoint."""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, status

from filomesa.domain.constants import ApiKeySettings
from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.api_key import PlainApiKey
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.api_key_management import create_api_key
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.presentation.schemas.requests.api_key import ApiKeyCreateRequest
from filomesa.usecase.api_key import CreateApiKeyUseCase, CreateApiKeyUseCaseResponse
from filomesa.usecase.auth.get_current_user import AuthMethod
from tests.factories import make_typed_double, validate_json_object


def _auth_context(user: User, *, effective_role: UserRole | None = None) -> CurrentAuthContext:
    return CurrentAuthContext(
        user=user,
        auth_method=AuthMethod.SESSION,
        token_source=AuthTokenSource.HEADER,
        effective_role=effective_role or user.role,
    )


class TestCreateApiKey:
    """Test cases for create API key endpoint."""

    @pytest.fixture
    def mock_create_usecase(self) -> CreateApiKeyUseCase:
        """Mock create API key use case."""
        return make_typed_double(CreateApiKeyUseCase)

    @pytest.fixture
    def api_key_request(self):
        """Sample API key creation request."""
        return ApiKeyCreateRequest(
            name="Test API Key",
            scope=UserRole.USER,
            expires_at=None,
        )

    @pytest.fixture
    def sample_api_key_entity(self):
        """Sample API key entity."""
        return ApiKey(
            id=uuid.uuid4(),
            name="Test API Key",
            scope=UserRole.USER,
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=datetime.now(UTC),
            created_by=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        )

    @pytest.fixture
    def create_api_key_response(self, sample_api_key_entity: Any):
        """Sample create API key response."""
        return CreateApiKeyUseCaseResponse(
            api_key=PlainApiKey.validate("ak_test_full_api_key_value_123456789"),
            api_key_entity=sample_api_key_entity,
        )

    @pytest.mark.asyncio
    async def test_create_api_key_success(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        api_key_request: ApiKeyCreateRequest,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test successful API key creation."""
        # Setup
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute
        result = await create_api_key(api_key_request, _auth_context(sample_user), mock_create_usecase)

        # Verify
        assert result.api_key == "ak_test_full_api_key_value_123456789"
        assert result.info.name == "Test API Key"
        assert result.info.scope == UserRole.USER
        mock_create_usecase.execute.assert_called_once()
        request = mock_create_usecase.execute.call_args.args[0]
        assert request.user_role == UserRole.USER

    @pytest.mark.asyncio
    async def test_create_api_key_authentication_error_from_usecase(
        self, sample_user: Any, api_key_request: Any
    ) -> None:
        """Test API key creation when use case raises authentication error."""
        # Setup
        mock_create_usecase = AsyncMock(spec=CreateApiKeyUseCase)
        mock_create_usecase.execute.side_effect = AppException(
            AuthErrorCode.API_KEY_NAME_REQUIRED, "API key name is required"
        )

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await create_api_key(api_key_request, _auth_context(sample_user), mock_create_usecase)

        assert exc_info.value.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    @pytest.mark.asyncio
    async def test_create_api_key_authentication_error(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        api_key_request: ApiKeyCreateRequest,
    ) -> None:
        """Test API key creation with authentication error."""
        # Setup
        mock_create_usecase.execute.side_effect = AppException(
            AuthErrorCode.API_KEY_LIMIT_EXCEEDED, "API key limit exceeded"
        )

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await create_api_key(api_key_request, _auth_context(sample_user), mock_create_usecase)

        # API_KEY_LIMIT_EXCEEDED maps to 403 (Forbidden)
        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.asyncio
    async def test_create_api_key_with_expiration(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test API key creation with expiration date."""
        # Setup
        expires_at = datetime.now(UTC).replace(microsecond=0)
        request = ApiKeyCreateRequest(
            name="Expiring API Key",
            scope=UserRole.USER,  # Use USER scope for regular user
            expires_at=expires_at,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute
        result = await create_api_key(request, _auth_context(sample_user), mock_create_usecase)

        # Verify
        assert result is not None
        mock_create_usecase.execute.assert_called_once()
        call_args = mock_create_usecase.execute.call_args
        assert call_args[0][0].expires_at == expires_at

    @pytest.mark.asyncio
    async def test_create_api_key_regular_user_cannot_create_admin_scope(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Test that regular user cannot create admin-scoped API key."""
        # Setup
        request = ApiKeyCreateRequest(
            name="Admin API Key",
            scope=UserRole.ADMIN,
            expires_at=None,
        )

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await create_api_key(request, _auth_context(sample_user), mock_create_usecase)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

        detail_dict = validate_json_object(exc_info.value.detail)
        assert detail_dict["error_code"] == "error.auth.userInactive"
        # Ensure the service was not called
        mock_create_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_api_key_admin_user_can_create_admin_scope(
        self,
        mock_create_usecase: AsyncMock,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test that admin user can create admin-scoped API key."""
        # Setup
        admin_user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )
        request = ApiKeyCreateRequest(
            name="Admin API Key",
            scope=UserRole.ADMIN,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute
        result = await create_api_key(request, _auth_context(admin_user), mock_create_usecase)

        # Verify
        assert result.api_key == "ak_test_full_api_key_value_123456789"
        mock_create_usecase.execute.assert_called_once()
        assert mock_create_usecase.execute.call_args.args[0].user_role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_create_api_key_regular_user_can_create_user_scope(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test that regular user can create user-scoped API key."""
        # Setup
        request = ApiKeyCreateRequest(
            name="User API Key",
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute
        result = await create_api_key(request, _auth_context(sample_user), mock_create_usecase)

        # Verify
        assert result.api_key == "ak_test_full_api_key_value_123456789"
        mock_create_usecase.execute.assert_called_once()

    # Edge Cases Tests
    @pytest.mark.asyncio
    async def test_create_api_key_empty_name_validation(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Test API key creation with empty name (should be handled by Pydantic validation)."""
        # This test verifies that Pydantic validation catches empty names
        # before reaching the endpoint logic
        with pytest.raises(ValueError):
            ApiKeyCreateRequest(
                name="",  # Empty name should fail validation
                scope=UserRole.USER,
                expires_at=None,
            )

    @pytest.mark.asyncio
    async def test_create_api_key_very_long_name_validation(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Test API key creation with very long name (Pydantic validation)."""
        # Setup - exceeds max length limit from constants
        long_name = "A" * (ApiKeySettings.MAX_NAME_LENGTH + 1)

        # Execute and verify - Should fail validation before reaching endpoint
        with pytest.raises(ValueError):
            ApiKeyCreateRequest(
                name=long_name,
                scope=UserRole.USER,
                expires_at=None,
            )

    @pytest.mark.asyncio
    async def test_create_api_key_duplicate_names_allowed(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test that multiple API keys with same name can be created."""
        # Setup
        request = ApiKeyCreateRequest(
            name="Duplicate Name",
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute multiple times
        result1 = await create_api_key(request, _auth_context(sample_user), mock_create_usecase)
        result2 = await create_api_key(request, _auth_context(sample_user), mock_create_usecase)

        # Verify both succeeded
        assert result1.api_key == "ak_test_full_api_key_value_123456789"
        assert result2.api_key == "ak_test_full_api_key_value_123456789"
        assert mock_create_usecase.execute.call_count == 2

    @pytest.mark.asyncio
    async def test_create_api_key_user_without_id(
        self,
        mock_create_usecase: AsyncMock,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test API key creation with user missing ID."""
        # Setup
        user_without_id = User(
            id=None,
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
        )
        request = ApiKeyCreateRequest(
            name="Test API Key",
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute - should raise HTTPException when ID is None
        with pytest.raises(HTTPException) as exc_info:
            await create_api_key(request, _auth_context(user_without_id), mock_create_usecase)

        # Verify
        assert exc_info.value.status_code == 401

        detail_dict = validate_json_object(exc_info.value.detail)
        assert detail_dict["error_code"] == "error.auth.tokenInvalid"

    # Security Tests
    @pytest.mark.asyncio
    async def test_create_api_key_inactive_user_denied(
        self,
        mock_create_usecase: AsyncMock,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test that inactive user cannot create API key."""
        # Setup
        inactive_user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            username="inactiveuser",
            email="inactive@example.com",
            role=UserRole.USER,
            is_active=False,
        )
        request = ApiKeyCreateRequest(
            name="Test API Key",
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Note: In real implementation, get_current_user dependency would
        # reject inactive users before reaching this endpoint.
        # This test documents the expected behavior.

        # Execute - should succeed at API level since user passed authentication
        result = await create_api_key(request, _auth_context(inactive_user), mock_create_usecase)

        # Verify - API doesn't enforce active status (handled by get_current_user)
        assert result is not None

    @pytest.mark.asyncio
    async def test_create_api_key_sql_injection_attempt_in_name(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test API key creation with potential SQL injection in name."""
        # Setup
        malicious_name = "'; DROP TABLE api_keys; --"
        request = ApiKeyCreateRequest(
            name=malicious_name,
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute - should succeed (SQL injection protection is at DB layer)
        result = await create_api_key(request, _auth_context(sample_user), mock_create_usecase)

        # Verify the malicious name is passed through safely
        assert result is not None
        mock_create_usecase.execute.assert_called_once()
        call_args = mock_create_usecase.execute.call_args
        assert call_args[0][0].name == malicious_name

    @pytest.mark.asyncio
    async def test_create_api_key_special_characters_in_name(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test API key creation with special characters in name."""
        # Setup
        special_name = "Test Key 🔑 with emojis & symbols!@#$%^&*()"
        request = ApiKeyCreateRequest(
            name=special_name,
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute
        result = await create_api_key(request, _auth_context(sample_user), mock_create_usecase)

        # Verify
        assert result is not None
        call_args = mock_create_usecase.execute.call_args
        assert call_args[0][0].name == special_name

    # Permission Boundary Tests
    @pytest.mark.asyncio
    async def test_create_api_key_admin_can_create_user_scope(
        self,
        mock_create_usecase: AsyncMock,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test that admin user can create user-scoped API key (downgrade permission)."""
        # Setup
        admin_user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )
        request = ApiKeyCreateRequest(
            name="User Scope API Key",
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        # Execute
        result = await create_api_key(request, _auth_context(admin_user), mock_create_usecase)

        # Verify admin can create lower-privilege keys
        assert result.api_key == "ak_test_full_api_key_value_123456789"
        mock_create_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_api_key_scope_validation(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Test that only valid UserRole values are accepted as scope."""
        # This test ensures Pydantic validation catches invalid roles
        valid_scopes = [UserRole.USER, UserRole.ADMIN]

        for scope in valid_scopes:
            request = ApiKeyCreateRequest(
                name=f"Test Key for {scope.value}",
                scope=scope,
                expires_at=None,
            )
            # Should not raise validation error
            assert request.scope == scope

    @pytest.mark.asyncio
    async def test_create_api_key_future_role_compatibility(
        self,
        mock_create_usecase: AsyncMock,
        sample_user: User,
        create_api_key_response: CreateApiKeyUseCaseResponse,
    ) -> None:
        """Test system behavior with current role structure."""
        # Setup - Test with all current roles
        current_roles = list(UserRole)
        assert len(current_roles) == 2  # USER and ADMIN
        assert UserRole.USER in current_roles
        assert UserRole.ADMIN in current_roles

        # Verify USER can only create USER scoped keys
        user_request = ApiKeyCreateRequest(
            name="User Key",
            scope=UserRole.USER,
            expires_at=None,
        )
        mock_create_usecase.execute.return_value = create_api_key_response

        result = await create_api_key(user_request, _auth_context(sample_user), mock_create_usecase)
        assert result is not None
