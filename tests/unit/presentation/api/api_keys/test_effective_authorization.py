"""Tests for API-key authorization based on effective account role."""

import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, status

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.api_key_management import create_api_key
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.presentation.schemas.requests.api_key import ApiKeyCreateRequest
from filomesa.usecase.api_key import CreateApiKeyUseCase
from filomesa.usecase.auth.get_current_user import AuthMethod


def _auth_context(user: User, *, effective_role: UserRole) -> CurrentAuthContext:
    return CurrentAuthContext(
        user=user,
        auth_method=AuthMethod.API_KEY,
        token_source=AuthTokenSource.HEADER,
        api_key_scope=effective_role,
        effective_role=effective_role,
    )


class TestEffectiveApiKeyAuthorization:
    @pytest.mark.asyncio
    async def test_admin_owner_with_user_scope_cannot_create_admin_key(
        self,
    ) -> None:
        mock_create_usecase = AsyncMock(spec=CreateApiKeyUseCase)
        admin_owner = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
            username="admin-owner",
            email="admin-owner@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )
        request = ApiKeyCreateRequest(name="Admin API Key", scope=UserRole.ADMIN, expires_at=None)

        with pytest.raises(HTTPException) as exc_info:
            await create_api_key(request, _auth_context(admin_owner, effective_role=UserRole.USER), mock_create_usecase)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
        mock_create_usecase.execute.assert_not_called()
