"""Tests for effective authorization roles resolved from credentials."""

import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi import Depends, FastAPI, status

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import get_get_current_user_usecase
from filomesa.usecase.auth import GetCurrentUserUseCase, GetCurrentUserUseCaseResponse
from filomesa.usecase.auth.get_current_user import AuthMethod
from tests.factories import make_http_test_client
from tests.settings_factory import make_test_settings


class TestEffectiveAuthorizationRole:
    @pytest.mark.parametrize(
        ("account_role", "api_key_scope", "expected_status"),
        [
            (UserRole.ADMIN, UserRole.ADMIN, status.HTTP_200_OK),
            (UserRole.ADMIN, UserRole.USER, status.HTTP_403_FORBIDDEN),
            (UserRole.USER, UserRole.ADMIN, status.HTTP_403_FORBIDDEN),
            (UserRole.USER, UserRole.USER, status.HTTP_403_FORBIDDEN),
        ],
        ids=["admin-admin", "admin-user", "user-admin", "user-user"],
    )
    def test_admin_dependency_uses_api_key_scope(
        self,
        account_role: UserRole,
        api_key_scope: UserRole,
        expected_status: int,
    ) -> None:
        owner = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="owner",
            email="owner@example.com",
            role=account_role,
            is_active=True,
        )
        auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
        auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
            user=owner,
            auth_method=AuthMethod.API_KEY,
            api_key_scope=api_key_scope,
        )
        app = FastAPI()
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase

        @app.get("/admin")
        async def admin_route(_user: User = Depends(AccessControl(permit={UserRole.ADMIN}))) -> dict[str, str]:
            return {"result": "allowed"}

        add_exception_handlers(app)
        client = make_http_test_client(app)
        response = client.get("/admin", headers={"Authorization": "Bearer scoped-api-key"})

        assert response.status_code == expected_status
        auth_usecase.execute.assert_awaited_once()

    def test_session_admin_access_uses_saved_account_role(self) -> None:
        admin = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )
        auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
        auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=admin)
        app = FastAPI()
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase

        @app.get("/admin")
        async def admin_route(_user: User = Depends(AccessControl(permit={UserRole.ADMIN}))) -> dict[str, str]:
            return {"result": "allowed"}

        add_exception_handlers(app)
        client = make_http_test_client(app)
        response = client.get("/admin", headers={"Authorization": "Bearer session-token"})

        assert response.status_code == status.HTTP_200_OK
