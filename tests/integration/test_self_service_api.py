"""HTTP integration coverage for authenticated user self-service routes."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.server_factory import create_app_factory
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.factories import make_http_test_client
from tests.integration.test_login_settings_composition import _create_login_user


def test_self_service_routes_use_session_principal_and_csrf(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Authenticated self-service writes use the cookie principal and CSRF contract."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")

    app = create_app_factory()

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        assert client.get("/auth/csrf").status_code == 200
        assert client.post("/auth/login", data={"username": username, "password": password}).status_code == 200
        csrf_token = client.cookies[CSRF_COOKIE]

        missing_csrf = client.put("/api/users/me", json={"username": "renamed"})
        assert missing_csrf.status_code == 403

        headers = {str(AuthHeaderName.CSRF_TOKEN): csrf_token}
        profile_response = client.put(
            "/api/users/me",
            json={"username": "renamed"},
            headers=headers,
        )
        assert profile_response.status_code == 200
        assert profile_response.json()["username"] == "renamed"

        password_response = client.put(
            "/api/users/me/password",
            json={"current_password": password, "new_password": "NewPassword456!"},
            headers=headers,
        )
        assert password_response.status_code == 204
        assert client.get("/api/users/me").status_code == 401
