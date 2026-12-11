"""Login -> refresh -> me -> logout cookie round trip through the real app, settings composition, and database."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

import httpx2
import pytest
from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.server_factory import create_app_factory
from tests import auth_cookie_names
from tests.factories import make_http_test_client
from tests.integration.test_login_settings_composition import _create_login_user

# Access session lifetime is a database-backed system setting; this is its seeded default (one hour).
_ACCESS_SESSION_SECONDS = 3600
_REFRESH_TOKEN_SECONDS = 56789
_REFRESH_PATH = "/auth/refresh"


def _compose_settings_env(monkeypatch: pytest.MonkeyPatch, *, runtime_url: str, cookie_secure: bool) -> None:
    monkeypatch.setenv("FILOMESA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", str(cookie_secure).lower())
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_EXPIRE_SECONDS", str(_REFRESH_TOKEN_SECONDS))
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")


@contextmanager
def _composed_client(base_url: str) -> Generator[httpx2.Client]:
    app = create_app_factory()
    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url=base_url, same_origin=True) as client,
    ):
        yield client


def _set_cookie_attributes(response: httpx2.Response, cookie_name: str) -> dict[str, str]:
    """Parse the Set-Cookie header for ``cookie_name`` into lower-cased attribute names (flags map to "")."""
    prefix = f"{cookie_name}="
    header = next(h for h in response.headers.get_list("set-cookie") if h.startswith(prefix))
    attributes: dict[str, str] = {}
    for part in header.split(";")[1:]:
        name, _, value = part.strip().partition("=")
        attributes[name.lower()] = value
    return attributes


class _CookieNames(BaseModel):
    model_config = ConfigDict(frozen=True)

    session: str
    refresh: str
    csrf: str


def _cookie_names(*, cookie_secure: bool) -> _CookieNames:
    if cookie_secure:
        return _CookieNames(
            session=auth_cookie_names.SESSION_COOKIE,
            refresh=auth_cookie_names.REFRESH_COOKIE,
            csrf=auth_cookie_names.CSRF_COOKIE,
        )
    return _CookieNames(
        session=auth_cookie_names.INSECURE_SESSION_COOKIE,
        refresh=auth_cookie_names.INSECURE_REFRESH_COOKIE,
        csrf=auth_cookie_names.INSECURE_CSRF_COOKIE,
    )


def _csrf_header(client: httpx2.Client, names: _CookieNames | None = None) -> dict[str, str]:
    """Copy the CSRF cookie into the header like the frontend api-client; defaults to plain-HTTP cookie names."""
    csrf_name = (names or _cookie_names(cookie_secure=False)).csrf
    return {AuthHeaderName.CSRF_TOKEN: client.cookies[csrf_name]}


def _assert_login_cookie_attributes(response: httpx2.Response, names: _CookieNames, *, cookie_secure: bool) -> None:
    expectations = {
        names.session: ("/", str(_ACCESS_SESSION_SECONDS), True),
        names.refresh: (_REFRESH_PATH, str(_REFRESH_TOKEN_SECONDS), True),
        names.csrf: ("/", str(_REFRESH_TOKEN_SECONDS), False),
    }
    for name, (path, max_age, http_only) in expectations.items():
        attributes = _set_cookie_attributes(response, name)
        assert attributes["path"] == path, name
        assert attributes["max-age"] == max_age, name
        assert attributes["samesite"].lower() == "lax", name
        assert ("secure" in attributes) is cookie_secure, name
        assert ("httponly" in attributes) is http_only, name


@pytest.mark.parametrize(
    ("cookie_secure", "base_url"),
    [(False, "http://testserver"), (True, "https://testserver")],
)
def test_login_refresh_me_logout_round_trip(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    cookie_secure: bool,
    base_url: str,
) -> None:
    """Cookies issued by login must drive refresh rotation, identity lookup, and logout revocation."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    _compose_settings_env(monkeypatch, runtime_url=isolated_runtime_database_url, cookie_secure=cookie_secure)

    names = _cookie_names(cookie_secure=cookie_secure)

    with _composed_client(base_url) as client:
        csrf = client.get("/auth/csrf")
        assert csrf.status_code == 200
        assert csrf.json() == {"cookie_name": names.csrf}
        login = client.post("/auth/login", data={"username": username, "password": password})
        assert login.status_code == 200
        _assert_login_cookie_attributes(login, names, cookie_secure=cookie_secure)
        login_refresh = client.cookies[names.refresh]
        login_session = client.cookies[names.session]

        refreshed = client.post(_REFRESH_PATH, headers=_csrf_header(client, names))
        assert refreshed.status_code == 200, refreshed.text
        # The refresh cookie must reach /auth/refresh and rotate; it must not leak to other paths.
        assert f"{names.refresh}={login_refresh}" in refreshed.request.headers["cookie"]
        current_refresh = client.cookies[names.refresh]
        assert current_refresh != login_refresh
        assert client.cookies[names.session] != login_session
        refresh_attributes = _set_cookie_attributes(refreshed, names.refresh)
        assert refresh_attributes["path"] == _REFRESH_PATH
        assert refresh_attributes["max-age"] == str(_REFRESH_TOKEN_SECONDS)
        assert ("secure" in refresh_attributes) is cookie_secure
        assert "httponly" in refresh_attributes
        session_attributes = _set_cookie_attributes(refreshed, names.session)
        assert session_attributes["max-age"] == str(_ACCESS_SESSION_SECONDS)

        me = client.get("/api/users/me")
        assert me.status_code == 200
        assert me.json()["username"] == username
        assert names.refresh not in me.request.headers["cookie"]

        # Keep the pre-logout cookies in a separate jar to probe the current refresh credential afterwards.
        pre_logout_cookies = httpx2.Cookies(client.cookies)

        logout = client.post("/auth/logout", headers=_csrf_header(client, names))
        assert logout.status_code == 200, logout.text
        assert client.get("/api/users/me").status_code == 401

        client.cookies = pre_logout_cookies
        replay = client.post(_REFRESH_PATH, headers=_csrf_header(client, names))
        assert replay.status_code == 401, replay.text
        assert replay.json()["error_code"] == AuthErrorCode.TOKEN_INVALID


def test_refresh_without_csrf_header_is_rejected(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A session-cookie refresh that omits the CSRF header must fail with csrfTokenMissing."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    _compose_settings_env(monkeypatch, runtime_url=isolated_runtime_database_url, cookie_secure=False)

    with _composed_client("http://testserver") as client:
        assert client.get("/auth/csrf").status_code == 200
        assert client.post("/auth/login", data={"username": username, "password": password}).status_code == 200

        rejected = client.post(_REFRESH_PATH)

        assert rejected.status_code == 403, rejected.text
        assert rejected.json()["error_code"] == AuthErrorCode.CSRF_TOKEN_MISSING
