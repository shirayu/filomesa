"""Tests for API key mutation authentication admission."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.api_key import PlainApiKey
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.api_key_management import router
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_create_api_key_usecase,
    get_deactivate_api_key_usecase,
    get_get_current_user_usecase,
)
from filomesa.usecase.api_key import (
    CreateApiKeyUseCase,
    CreateApiKeyUseCaseResponse,
    DeactivateApiKeyUseCase,
    DeactivateApiKeyUseCaseResponse,
)
from filomesa.usecase.auth import GetCurrentUserUseCase, GetCurrentUserUseCaseResponse
from tests.auth_cookie_names import SESSION_COOKIE
from tests.settings_factory import make_test_settings


def _sample_user() -> User:
    return User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _create_client(auth_usecase: AsyncMock, usecase: AsyncMock) -> TestClient:
    app = FastAPI()
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    app.include_router(router)
    app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
    app.dependency_overrides[get_create_api_key_usecase] = lambda: usecase
    add_exception_handlers(app)
    return TestClient(app)


def _deactivate_client(auth_usecase: AsyncMock, usecase: AsyncMock) -> TestClient:
    app = FastAPI()
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    app.include_router(router)
    app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
    app.dependency_overrides[get_deactivate_api_key_usecase] = lambda: usecase
    add_exception_handlers(app)
    return TestClient(app)


def _create_response() -> CreateApiKeyUseCaseResponse:
    return CreateApiKeyUseCaseResponse(
        api_key=PlainApiKey.validate("ak_test_full_api_key_value_123456789"),
        api_key_entity=ApiKey(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            name="test-key",
            scope=UserRole.USER,
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=datetime.now(UTC),
            created_by=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        ),
    )


def test_create_route_rejects_missing_session_before_mutation() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    usecase = AsyncMock(spec=CreateApiKeyUseCase)

    with _create_client(auth_usecase, usecase) as client:
        response = client.post(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}",
            json={"name": "test-key", "scope": "user"},
        )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    auth_usecase.execute.assert_not_awaited()
    usecase.execute.assert_not_awaited()


def test_create_route_rejects_invalid_session_before_mutation() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_INVALID)
    usecase = AsyncMock(spec=CreateApiKeyUseCase)

    with _create_client(auth_usecase, usecase) as client:
        response = client.post(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}",
            headers={"Authorization": "Bearer invalid-session"},
            json={"name": "test-key", "scope": "user"},
        )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    auth_usecase.execute.assert_not_awaited()
    usecase.execute.assert_not_awaited()


def test_create_route_rejects_non_admin_admin_scope_before_mutation() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
        user=_sample_user(),
        auth_session_id=uuid.uuid4(),
    )
    usecase = AsyncMock(spec=CreateApiKeyUseCase)

    with _create_client(auth_usecase, usecase) as client:
        response = client.post(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}",
            cookies={SESSION_COOKIE: "valid-session"},
            json={"name": "admin-key", "scope": "admin"},
        )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    auth_usecase.execute.assert_awaited_once()
    usecase.execute.assert_not_awaited()


def test_create_route_rejects_api_key_before_mutation() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=_sample_user())
    usecase = AsyncMock(spec=CreateApiKeyUseCase)
    usecase.execute.return_value = _create_response()

    with _create_client(auth_usecase, usecase) as client:
        response = client.post(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}",
            headers={"Authorization": "Bearer valid-session"},
            json={"name": "test-key", "scope": "user"},
        )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    auth_usecase.execute.assert_not_awaited()
    usecase.execute.assert_not_awaited()


def test_create_route_accepts_cookie_session() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
        user=_sample_user(),
        auth_session_id=uuid.uuid4(),
    )
    usecase = AsyncMock(spec=CreateApiKeyUseCase)
    usecase.execute.return_value = _create_response()

    with _create_client(auth_usecase, usecase) as client:
        client.cookies.set(SESSION_COOKIE, "cookie-session")
        response = client.post(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}",
            json={"name": "test-key", "scope": "user"},
        )

    assert response.status_code == status.HTTP_200_OK
    auth_usecase.execute.assert_awaited_once()
    usecase.execute.assert_awaited_once()


def test_deactivate_route_rejects_missing_session_before_mutation() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    usecase = AsyncMock(spec=DeactivateApiKeyUseCase)
    api_key_id = uuid.uuid4()

    with _deactivate_client(auth_usecase, usecase) as client:
        response = client.delete(f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}/{api_key_id}")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    auth_usecase.execute.assert_not_awaited()
    usecase.execute.assert_not_awaited()


def test_deactivate_route_rejects_invalid_session_before_mutation() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_INVALID)
    usecase = AsyncMock(spec=DeactivateApiKeyUseCase)
    api_key_id = uuid.uuid4()

    with _deactivate_client(auth_usecase, usecase) as client:
        response = client.delete(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}/{api_key_id}",
            headers={"Authorization": "Bearer invalid-session"},
        )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    auth_usecase.execute.assert_awaited_once()
    usecase.execute.assert_not_awaited()


def test_deactivate_route_accepts_authenticated_request() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=_sample_user())
    usecase = AsyncMock(spec=DeactivateApiKeyUseCase)
    usecase.execute.return_value = DeactivateApiKeyUseCaseResponse(
        success=True,
        message="API key deactivated successfully",
        deactivated_key_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
    )
    api_key_id = uuid.UUID("00000000-0000-0000-0000-000000000003")

    with _deactivate_client(auth_usecase, usecase) as client:
        response = client.delete(
            f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}/{api_key_id}",
            headers={"Authorization": "Bearer valid-session"},
        )

    assert response.status_code == status.HTTP_200_OK
    auth_usecase.execute.assert_awaited_once()
    usecase.execute.assert_awaited_once()
