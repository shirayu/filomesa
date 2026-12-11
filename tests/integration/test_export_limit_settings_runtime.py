"""HTTP integration coverage for the admin export limit hot-swap path."""

from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock, patch

import pytest

from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.server_factory import create_app_factory
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.factories import make_http_test_client
from tests.integration.test_login_settings_composition import _create_login_user
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


def _configure_runtime_app(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    monkeypatch.setenv("FILOMESA_DATABASE_URL", database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-token-pepper-00000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-auth-session-token-pepper-000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", TEST_RUNTIME_WRITE_TOKEN)
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")


@pytest.mark.integration
def test_admin_export_limit_update_is_applied_without_restart(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admin PUT hot-swap must change the limit `chat_export` enforces on the next request."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)
    app = create_app_factory()
    assert app.state.settings.export.zip_max_sessions != 1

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
        headers = {str(AuthHeaderName.CSRF_TOKEN): csrf_token}

        session_ids = [str(uuid.uuid4()), str(uuid.uuid4())]

        before_response = client.post(
            "/api/sessions/export/zip",
            json={"session_ids": session_ids},
            headers=headers,
        )
        assert before_response.status_code == 404
        assert "not found" in before_response.json()["detail"]
        assert "must contain at most" not in before_response.json()["detail"]

        put_response = client.put(
            "/api/admin/settings/export",
            json={
                "zip_max_sessions": 1,
                "zip_max_media_total_bytes": 1_000_000,
                "zip_import_max_archive_bytes": 1_000_000,
                "zip_import_max_uncompressed_bytes": 1_000_000,
                "zip_import_max_members": 10,
                "export_job_retention_seconds": 259_200,
                "export_job_max_archive_bytes": 3_221_225_472,
            },
            headers=headers,
        )
        assert put_response.status_code == 200
        assert put_response.json()["export"]["zip_max_sessions"] == 1
        assert put_response.json()["export"]["export_job_retention_seconds"] == 259_200
        assert put_response.json()["export"]["export_job_max_archive_bytes"] == 3_221_225_472
        assert app.state.settings.export.zip_max_sessions == 1

        incomplete_update_response = client.put(
            "/api/admin/settings/export",
            json={
                "zip_max_sessions": 1,
                "zip_max_media_total_bytes": 1_000_000,
                "zip_import_max_archive_bytes": 1_000_000,
                "zip_import_max_uncompressed_bytes": 1_000_000,
                "zip_import_max_members": 10,
            },
            headers=headers,
        )
        assert incomplete_update_response.status_code == 422
        readback_response = client.get("/api/admin/settings", headers=headers)
        assert readback_response.status_code == 200
        assert readback_response.json()["export"]["export_job_retention_seconds"] == 259_200
        assert readback_response.json()["export"]["export_job_max_archive_bytes"] == 3_221_225_472

        after_response = client.post(
            "/api/sessions/export/zip",
            json={"session_ids": session_ids},
            headers=headers,
        )
        assert after_response.status_code == 422
        assert "at most 1 sessions" in after_response.json()["detail"]
