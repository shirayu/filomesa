"""Tests for API key management endpoints (deactivate, scopes)."""

import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, status

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.api_key_management import deactivate_api_key, get_api_key_scopes
from filomesa.usecase.api_key import (
    DeactivateApiKeyUseCase,
    DeactivateApiKeyUseCaseResponse,
    GetApiKeyScopesUseCase,
    GetApiKeyScopesUseCaseResponse,
)


class TestDeactivateApiKey:
    """Test cases for deactivate API key endpoint."""

    @pytest.fixture
    def mock_usecase(self):
        """Mock auth service with API key service."""
        service = AsyncMock(spec=DeactivateApiKeyUseCase)
        service.api_key_service = AsyncMock()
        return service

    @pytest.mark.asyncio
    async def test_deactivate_api_key_success(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        """Test successful API key deactivation."""
        # Setup
        api_key_id = uuid.uuid4()
        mock_usecase.execute.return_value = DeactivateApiKeyUseCaseResponse(
            success=True,
            message="API key deactivated successfully",
            deactivated_key_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
        )

        # Execute
        result = await deactivate_api_key(api_key_id, sample_user, mock_usecase)

        # Verify
        assert result.message == "API key deactivated successfully"
        assert result.deactivated_key_id == uuid.UUID("00000000-0000-0000-0000-000000000002")
        # Verify the request object passed to execute method
        call_args = mock_usecase.execute.call_args
        assert call_args[0][0].api_key_id == api_key_id
        assert call_args[0][0].user_id == uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.mark.asyncio
    async def test_deactivate_api_key_not_found(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        """Test API key deactivation when key not found."""
        # Setup
        api_key_id = uuid.uuid4()
        mock_usecase.execute.side_effect = AppException(
            AuthErrorCode.API_KEY_NOT_FOUND, "API key not found or access denied"
        )

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await deactivate_api_key(api_key_id, sample_user, mock_usecase)

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        # AuthenticationError is mapped to 401 by BaseError.to_http_exception

    @pytest.mark.asyncio
    async def test_deactivate_api_key_service_unavailable(self, sample_user: User) -> None:
        """Test API key deactivation when service is unavailable."""
        # Setup
        mock_usecase = AsyncMock(spec=DeactivateApiKeyUseCase)
        mock_usecase.execute.side_effect = Exception("Service unavailable")
        api_key_id = uuid.uuid4()

        # Execute and verify
        with pytest.raises(Exception) as exc_info:
            await deactivate_api_key(api_key_id, sample_user, mock_usecase)

        assert "Service unavailable" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_deactivate_api_key_authentication_error(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        """Test API key deactivation with authentication error."""
        # Setup
        api_key_id = uuid.uuid4()
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.API_KEY_NOT_FOUND, "API key not found")

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await deactivate_api_key(api_key_id, sample_user, mock_usecase)

        # API_KEY_NOT_FOUND is authentication error, maps to 401
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


class TestGetApiKeyScopes:
    """Test cases for get API key scopes endpoint."""

    @pytest.fixture
    def mock_scopes_usecase(self):
        """Mock get API key scopes use case."""
        return AsyncMock(spec=GetApiKeyScopesUseCase)

    @pytest.mark.asyncio
    async def test_get_api_key_scopes_returns_usecase_scopes(self, mock_scopes_usecase: AsyncMock) -> None:
        """Test that the endpoint returns the scopes produced by the use case."""
        # Setup
        expected_scopes = [UserRole.USER, UserRole.ADMIN]
        mock_scopes_usecase.execute.return_value = GetApiKeyScopesUseCaseResponse(scopes=expected_scopes)

        # Execute
        result = await get_api_key_scopes(mock_scopes_usecase)

        # Verify
        assert result.scopes == expected_scopes
        mock_scopes_usecase.execute.assert_awaited_once()
