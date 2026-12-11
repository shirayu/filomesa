"""Origin admission for login, refresh, and cookie-backed mutations over the real auth routes."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api import session_auth
from filomesa.presentation.api.auth import CurrentAuthContext, get_current_auth_context
from filomesa.presentation.api.csrf import verify_csrf
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_authenticate_user_usecase,
    get_get_current_user_usecase,
    get_refresh_token_usecase,
)
from filomesa.usecase.auth import AuthenticateUserUseCaseResponse, RefreshTokenUseCaseResponse
from filomesa.usecase.auth.get_current_user import (
    AuthCredentialSource,
    AuthMethod,
    GetCurrentUserUseCaseRequest,
    GetCurrentUserUseCaseResponse,
)
from tests.settings_factory import make_test_settings

APP_ORIGIN = "http://app.example"
FRONTEND_ORIGIN = "https://frontend.example:8443"
EXPIRES_AT = datetime(2030, 1, 1, tzinfo=UTC)
USER = User(
    id=uuid.UUID("00000000-0000-0000-0000-000000000010"),
    username="testuser",
    email="test@example.com",
    role=UserRole.USER,
    is_active=True,
    created_at=datetime.now(UTC),
)


class _FakeAuthenticate:
    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, request: Any) -> AuthenticateUserUseCaseResponse:
        self.calls += 1
        return AuthenticateUserUseCaseResponse(
            user=USER, plain_session_token="s", session_expires_at=EXPIRES_AT, plain_refresh_token="r"
        )


class _FakeRefresh:
    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, request: Any) -> RefreshTokenUseCaseResponse:
        self.calls += 1
        return RefreshTokenUseCaseResponse(
            plain_session_token="s2", session_expires_at=EXPIRES_AT, plain_refresh_token="r2"
        )


class _FakeCurrentUser:
    """Accepts literal credentials only through the transport that owns them."""

    async def execute(self, request: GetCurrentUserUseCaseRequest) -> GetCurrentUserUseCaseResponse:
        if request.credential_source == AuthCredentialSource.HEADER and request.token == "good-key":
            return GetCurrentUserUseCaseResponse(user=USER, auth_method=AuthMethod.API_KEY, api_key_scope=UserRole.USER)
        if request.credential_source == AuthCredentialSource.COOKIE and request.token == "good-session":
            return GetCurrentUserUseCaseResponse(user=USER, auth_method=AuthMethod.SESSION)
        raise AppException(AuthErrorCode.TOKEN_INVALID)


class _Harness:
    def __init__(self, *, trusted_peer: bool | None = None) -> None:
        settings = make_test_settings()
        settings = settings.model_copy(
            update={"cors": settings.cors.model_copy(update={"origins": [FRONTEND_ORIGIN, "*"]})}
        )
        app = FastAPI(dependencies=[Depends(verify_csrf)])
        app.state.settings = settings
        app.include_router(session_auth.router)
        self.authenticate = _FakeAuthenticate()
        self.refresh = _FakeRefresh()
        app.dependency_overrides[get_authenticate_user_usecase] = lambda: self.authenticate
        app.dependency_overrides[get_refresh_token_usecase] = lambda: self.refresh
        app.dependency_overrides[get_get_current_user_usecase] = lambda: _FakeCurrentUser()

        @app.post("/probe")
        async def probe(_: CurrentAuthContext = Depends(get_current_auth_context)) -> dict[str, str]:
            return {"ok": "yes"}

        wrapped: Any = app
        if trusted_peer is not None:
            wrapped = ProxyHeadersMiddleware(
                app,  # pyright: ignore[reportArgumentType]  # FastAPI is an ASGI app; typeshed protocol mismatch.
                trusted_hosts="testclient" if trusted_peer else "10.9.9.9",
            )
        self.client = TestClient(wrapped, base_url=APP_ORIGIN)

    def login(self, headers: dict[str, str]) -> Any:
        return self.client.post("/auth/login", data={"username": "u", "password": "p"}, headers=headers)


def _error_code(response: Any) -> str:
    return str(response.json())


@pytest.mark.parametrize(
    ("headers", "admitted"),
    [
        ({"Origin": APP_ORIGIN}, True),
        ({"Origin": APP_ORIGIN, "Sec-Fetch-Site": "cross-site"}, True),
        ({"Origin": "HTTP://APP.EXAMPLE:80"}, True),
        ({"Origin": FRONTEND_ORIGIN, "Sec-Fetch-Site": "cross-site"}, True),
        ({"Origin": "https://frontend.example:8443", "Referer": "http://evil.example/x"}, True),
        ({"Origin": "http://evil.example", "Referer": APP_ORIGIN + "/page"}, False),
        ({"Origin": "http://evil.example", "Sec-Fetch-Site": "same-origin"}, False),
        ({"Origin": "null", "Referer": APP_ORIGIN + "/page"}, False),
        ({"Origin": "*"}, False),
        ({"Origin": "http://app.example.evil.example"}, False),
        ({"Origin": "http://app.example/path"}, False),
        ({"Origin": "not a url", "Referer": APP_ORIGIN + "/page"}, False),
        ({"Origin": "", "Referer": APP_ORIGIN + "/page"}, False),
        ({"Referer": APP_ORIGIN + "/some/page?q=1"}, True),
        ({"Referer": FRONTEND_ORIGIN + "/login", "Sec-Fetch-Site": "cross-site"}, True),
        ({"Referer": "http://evil.example/page", "Sec-Fetch-Site": "same-origin"}, False),
        ({"Referer": "garbage"}, False),
        ({"Sec-Fetch-Site": "same-origin"}, False),
        ({}, False),
    ],
)
def test_login_origin_decision_table(headers: dict[str, str], admitted: bool) -> None:
    harness = _Harness()

    response = harness.login(headers)

    if admitted:
        assert response.status_code == 200
        assert harness.authenticate.calls == 1
    else:
        assert response.status_code == 403
        assert AuthErrorCode.CSRF_TOKEN_INVALID in _error_code(response)
        assert harness.authenticate.calls == 0
        assert "set-cookie" not in response.headers


def test_login_requires_origin_even_with_authorization_header() -> None:
    harness = _Harness()

    response = harness.login({"Authorization": "Bearer good-key", "Origin": "http://evil.example"})

    assert response.status_code == 403
    assert harness.authenticate.calls == 0


def test_refresh_requires_trusted_origin_and_leaves_state_untouched() -> None:
    harness = _Harness()
    harness.client.cookies.set("__Secure-filomesa_refresh_token", "refresh", path="/auth/refresh")

    rejected = harness.client.post("/auth/refresh", headers={"Origin": "http://evil.example"})
    no_evidence = harness.client.post("/auth/refresh")

    assert rejected.status_code == no_evidence.status_code == 403
    assert harness.refresh.calls == 0
    assert "set-cookie" not in rejected.headers

    admitted = harness.client.post("/auth/refresh", headers={"Origin": FRONTEND_ORIGIN})
    assert admitted.status_code == 200
    assert harness.refresh.calls == 1


def test_refresh_rejects_authorization_header_even_from_trusted_origin() -> None:
    harness = _Harness()
    harness.client.cookies.set("__Secure-filomesa_refresh_token", "refresh", path="/auth/refresh")

    response = harness.client.post("/auth/refresh", headers={"Origin": APP_ORIGIN, "Authorization": "Bearer good-key"})

    assert response.status_code == 401
    assert harness.refresh.calls == 0


def test_refresh_rejects_empty_authorization_header() -> None:
    harness = _Harness()
    harness.client.cookies.set("__Secure-filomesa_refresh_token", "refresh", path="/auth/refresh")

    response = harness.client.post("/auth/refresh", headers={"Origin": APP_ORIGIN, "Authorization": ""})

    assert response.status_code == 401
    assert harness.refresh.calls == 0


def test_valid_api_key_needs_no_origin_and_wins_over_cookies() -> None:
    harness = _Harness()
    harness.client.cookies.set("__Secure-filomesa_session", "bad-session")

    response = harness.client.post("/probe", headers={"Authorization": "Bearer good-key"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "authorization", ["Bearer ", "Bearer", "Basic good-key", "Token good-key", "Bearer bad-key", ""]
)
def test_bad_authorization_header_never_falls_back_to_valid_session_cookie(authorization: str) -> None:
    harness = _Harness()
    token = secrets.token_urlsafe(16)
    harness.client.cookies.set("__Secure-filomesa_session", "good-session")
    harness.client.cookies.set("__Secure-filomesa_csrf_token", token)

    response = harness.client.post(
        "/probe", headers={"Authorization": authorization, "X-CSRF-Token": token, "Origin": APP_ORIGIN}
    )

    assert response.status_code == 401


def test_cookie_mutation_keeps_double_submit_and_adds_origin() -> None:
    harness = _Harness()
    token = secrets.token_urlsafe(16)
    harness.client.cookies.set("__Secure-filomesa_session", "good-session")
    harness.client.cookies.set("__Secure-filomesa_csrf_token", token)
    csrf = {"X-CSRF-Token": token}

    assert harness.client.post("/probe", headers={**csrf, "Origin": APP_ORIGIN}).status_code == 200
    assert harness.client.post("/probe", headers={**csrf, "Origin": FRONTEND_ORIGIN}).status_code == 200
    assert harness.client.post("/probe", headers=csrf).status_code == 403
    assert harness.client.post("/probe", headers={**csrf, "Origin": "http://evil.example"}).status_code == 403
    missing = harness.client.post("/probe", headers={"Origin": APP_ORIGIN})
    assert missing.status_code == 403
    assert AuthErrorCode.CSRF_TOKEN_MISSING in _error_code(missing)
    wrong = harness.client.post("/probe", headers={"X-CSRF-Token": "other", "Origin": APP_ORIGIN})
    assert AuthErrorCode.CSRF_TOKEN_INVALID in _error_code(wrong)


def test_logout_is_browser_session_only() -> None:
    harness = _Harness()
    harness.client.cookies.set("__Secure-filomesa_session", "good-session")

    response = harness.client.post("/auth/logout", headers={"Authorization": "Bearer good-key", "Origin": APP_ORIGIN})

    assert response.status_code == 401


def test_trusted_proxy_scheme_and_public_host_form_the_application_origin() -> None:
    harness = _Harness(trusted_peer=True)

    response = harness.login({"Origin": "https://app.example", "X-Forwarded-Proto": "https"})

    assert response.status_code == 200


def test_untrusted_peer_cannot_widen_origin_through_forwarded_headers() -> None:
    harness = _Harness(trusted_peer=False)

    by_proto = harness.login({"Origin": "https://app.example", "X-Forwarded-Proto": "https"})
    by_host = harness.login({"Origin": "http://evil.example", "X-Forwarded-Host": "evil.example"})

    assert by_proto.status_code == by_host.status_code == 403
    assert harness.authenticate.calls == 0


def test_trusted_peer_forwarded_host_does_not_widen_origin() -> None:
    harness = _Harness(trusted_peer=True)

    response = harness.login({"Origin": "http://evil.example", "X-Forwarded-Host": "evil.example"})

    assert response.status_code == 403
