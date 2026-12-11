"""HTTP-level admission tests for browser-session-only auth session endpoints.

Covers the contract that GET /auth/sessions, DELETE /auth/sessions/{id},
DELETE /auth/sessions, and POST /auth/logout accept only a cookie-authenticated
browser session, rejecting API key, Bearer session, and header+cookie
combinations with 401 error.auth.tokenInvalid and no side effects.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import generate_auth_session_id, generate_refresh_session_id
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth_sessions import router as auth_sessions_router
from filomesa.presentation.api.session_auth import router as session_auth_router
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_get_current_user_usecase,
    get_list_auth_sessions_usecase,
    get_logout_all_usecase,
    get_logout_usecase,
    get_revoke_auth_session_usecase,
)
from filomesa.usecase.auth import (
    ListAuthSessionsUseCase,
    ListAuthSessionsUseCaseResponse,
    LogoutAllUseCase,
    LogoutAllUseCaseResponse,
    LogoutUseCase,
    LogoutUseCaseResponse,
    RevokeAuthSessionUseCase,
    RevokeAuthSessionUseCaseResponse,
)
from filomesa.usecase.auth.get_current_user import AuthMethod, GetCurrentUserUseCase, GetCurrentUserUseCaseResponse
from tests.auth_cookie_names import SESSION_COOKIE
from tests.settings_factory import make_test_settings

_LIST_PATH = f"{APIPrefix.AUTH}{APIRoute.AUTH_SESSIONS}"
_LOGOUT_ALL_PATH = f"{APIPrefix.AUTH}{APIRoute.AUTH_LOGOUT_ALL}"
_LOGOUT_PATH = f"{APIPrefix.AUTH}{APIRoute.AUTH_LOGOUT}"
_TARGET_SESSION_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


def _sample_user() -> User:
    return User(
        id=uuid.uuid4(),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _revoke_path(auth_session_id: uuid.UUID) -> str:
    return f"{APIPrefix.AUTH}{APIRoute.AUTH_SESSIONS}/{auth_session_id}"


def _make_client(auth_usecase: AsyncMock) -> tuple[TestClient, tuple[AsyncMock, ...]]:
    app = FastAPI()
    app.include_router(session_auth_router)
    app.include_router(auth_sessions_router)
    list_usecase = AsyncMock(spec=ListAuthSessionsUseCase)
    revoke_usecase = AsyncMock(spec=RevokeAuthSessionUseCase)
    logout_all_usecase = AsyncMock(spec=LogoutAllUseCase)
    logout_usecase = AsyncMock(spec=LogoutUseCase)
    app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
    app.dependency_overrides[get_list_auth_sessions_usecase] = lambda: list_usecase
    app.dependency_overrides[get_revoke_auth_session_usecase] = lambda: revoke_usecase
    app.dependency_overrides[get_logout_all_usecase] = lambda: logout_all_usecase
    app.dependency_overrides[get_logout_usecase] = lambda: logout_usecase
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    add_exception_handlers(app)
    return TestClient(app), (list_usecase, revoke_usecase, logout_all_usecase, logout_usecase)


def _set_session_cookie(client: TestClient) -> None:
    client.cookies.set(SESSION_COOKIE, "cookie-session-token")


def _session_usecase(usecase: GetCurrentUserUseCase | None = None) -> AsyncMock:
    return usecase or AsyncMock(spec=GetCurrentUserUseCase)


def _api_key_response() -> GetCurrentUserUseCaseResponse:
    return GetCurrentUserUseCaseResponse(user=_sample_user(), auth_method=AuthMethod.API_KEY)


def _bearer_session_response() -> GetCurrentUserUseCaseResponse:
    return GetCurrentUserUseCaseResponse(
        user=_sample_user(),
        auth_method=AuthMethod.SESSION,
        auth_session_id=generate_auth_session_id(),
        refresh_session_id=generate_refresh_session_id(),
    )


def _cookie_session_response() -> GetCurrentUserUseCaseResponse:
    return GetCurrentUserUseCaseResponse(
        user=_sample_user(),
        auth_method=AuthMethod.SESSION,
        auth_session_id=generate_auth_session_id(),
        refresh_session_id=generate_refresh_session_id(),
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", _LIST_PATH),
        ("DELETE", _revoke_path(_TARGET_SESSION_ID)),
        ("DELETE", _LOGOUT_ALL_PATH),
        ("POST", _LOGOUT_PATH),
    ],
)
class TestBrowserSessionOnlyAdmission:
    def test_api_key_is_rejected_with_no_effect(self, method: str, path: str) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _api_key_response()

        client, endpoint_usecases = _make_client(auth_usecase)
        with client:
            response = client.request(method, path, headers={"Authorization": "Bearer ak_test_api_key"})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error_code"] == "error.auth.tokenInvalid"
        assert "set-cookie" not in {key.lower() for key in response.headers.keys()}
        auth_usecase.execute.assert_not_awaited()
        for endpoint_usecase in endpoint_usecases:
            endpoint_usecase.execute.assert_not_awaited()

    def test_bearer_session_is_rejected_with_no_effect(self, method: str, path: str) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _bearer_session_response()

        client, endpoint_usecases = _make_client(auth_usecase)
        with client:
            response = client.request(method, path, headers={"Authorization": "Bearer session-token-over-header"})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error_code"] == "error.auth.tokenInvalid"
        assert "set-cookie" not in {key.lower() for key in response.headers.keys()}
        auth_usecase.execute.assert_not_awaited()
        for endpoint_usecase in endpoint_usecases:
            endpoint_usecase.execute.assert_not_awaited()

    def test_header_and_cookie_combined_is_rejected_with_no_effect(self, method: str, path: str) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _bearer_session_response()

        client, endpoint_usecases = _make_client(auth_usecase)
        with client:
            _set_session_cookie(client)
            response = client.request(
                method,
                path,
                headers={"Authorization": "Bearer session-token-over-header"},
            )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error_code"] == "error.auth.tokenInvalid"
        assert "set-cookie" not in {key.lower() for key in response.headers.keys()}
        auth_usecase.execute.assert_not_awaited()
        for endpoint_usecase in endpoint_usecases:
            endpoint_usecase.execute.assert_not_awaited()


class TestBrowserSessionOnlyAcceptsCookie:
    def test_list_sessions_accepts_cookie_only_session(self) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _cookie_session_response()
        list_usecase = AsyncMock(spec=ListAuthSessionsUseCase)
        list_usecase.execute.return_value = ListAuthSessionsUseCaseResponse(sessions=[])

        app = FastAPI()
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        app.include_router(session_auth_router)
        app.include_router(auth_sessions_router)
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
        app.dependency_overrides[get_list_auth_sessions_usecase] = lambda: list_usecase
        add_exception_handlers(app)

        with TestClient(app) as client:
            _set_session_cookie(client)
            response = client.get(_LIST_PATH)

        assert response.status_code == status.HTTP_200_OK
        list_usecase.execute.assert_awaited_once()

    def test_logout_all_accepts_cookie_only_session_and_clears_cookies(self) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _cookie_session_response()
        logout_all_usecase = AsyncMock(spec=LogoutAllUseCase)
        logout_all_usecase.execute.return_value = LogoutAllUseCaseResponse(remaining_active_session_count=0)

        app = FastAPI()
        app.include_router(session_auth_router)
        app.include_router(auth_sessions_router)
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
        app.dependency_overrides[get_logout_all_usecase] = lambda: logout_all_usecase
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        add_exception_handlers(app)

        with TestClient(app) as client:
            _set_session_cookie(client)
            response = client.delete(_LOGOUT_ALL_PATH)

        assert response.status_code == status.HTTP_200_OK
        logout_all_usecase.execute.assert_awaited_once()
        assert "set-cookie" in {key.lower() for key in response.headers.keys()}

    def test_logout_accepts_cookie_only_session_and_clears_cookies(self) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _cookie_session_response()
        logout_usecase = AsyncMock(spec=LogoutUseCase)
        logout_usecase.execute.return_value = LogoutUseCaseResponse(remaining_active_session_count=0)

        app = FastAPI()
        app.include_router(session_auth_router)
        app.include_router(auth_sessions_router)
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
        app.dependency_overrides[get_logout_usecase] = lambda: logout_usecase
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        add_exception_handlers(app)

        with TestClient(app) as client:
            _set_session_cookie(client)
            response = client.post(_LOGOUT_PATH)

        assert response.status_code == status.HTTP_200_OK
        logout_usecase.execute.assert_awaited_once()
        assert "set-cookie" in {key.lower() for key in response.headers.keys()}

    def test_revoke_session_accepts_cookie_only_session(self) -> None:
        auth_usecase = _session_usecase()
        auth_usecase.execute.return_value = _cookie_session_response()
        revoke_usecase = AsyncMock(spec=RevokeAuthSessionUseCase)
        revoke_usecase.execute.return_value = RevokeAuthSessionUseCaseResponse()

        app = FastAPI()
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        app.include_router(session_auth_router)
        app.include_router(auth_sessions_router)
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
        app.dependency_overrides[get_revoke_auth_session_usecase] = lambda: revoke_usecase
        add_exception_handlers(app)

        with TestClient(app) as client:
            _set_session_cookie(client)
            response = client.delete(_revoke_path(_TARGET_SESSION_ID))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        revoke_usecase.execute.assert_awaited_once()
