"""HTTP integration coverage for Admin user expiration management."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.infrastructure.database.repositories.user import UserRepository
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


async def _read_expiration(database_url: str, user_id: UserId) -> datetime | None:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            user = await UserRepository(session).get_user_by_id(user_id)
        assert user is not None
        return user.expires_at
    finally:
        await engine.dispose()


def _response_expiration(response_json: dict[str, object]) -> datetime | None:
    value = response_json["expires_at"]
    if value is None:
        return None
    assert isinstance(value, str)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.mark.integration
def test_admin_user_expiration_api_round_trips_create_update_clear_and_omitted_preserve(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admin expiration mutations remain visible through API and a new DB session."""
    admin_username, admin_password = asyncio.run(_create_login_user(isolated_database_url))
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)
    app = create_app_factory()
    create_expiration = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
    update_expiration = datetime(2031, 2, 3, 4, 5, 6, tzinfo=UTC)
    preserved_expiration = datetime(2032, 3, 4, 5, 6, 7, tzinfo=UTC)
    username = f"expiration-api-{uuid.uuid4().hex[:12]}"

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        assert client.get("/auth/csrf").status_code == 200
        assert (
            client.post("/auth/login", data={"username": admin_username, "password": admin_password}).status_code == 200
        )
        csrf_token = client.cookies[CSRF_COOKIE]
        csrf_headers = {str(AuthHeaderName.CSRF_TOKEN): csrf_token}

        created = client.post(
            "/api/admin/users",
            headers=csrf_headers,
            json={
                "username": username,
                "email": f"{username}@example.com",
                "password": "IntegrationPassword123!",
                "expires_at": create_expiration.isoformat(),
            },
        )
        assert created.status_code == 201
        user_id: UserId = uuid.UUID(created.json()["id"])
        assert _response_expiration(created.json()) == create_expiration
        assert asyncio.run(_read_expiration(isolated_database_url, user_id)) == create_expiration

        path = f"/api/admin/users/{user_id}"
        read = client.get(path)
        assert read.status_code == 200
        assert _response_expiration(read.json()) == create_expiration

        updated = client.put(
            path,
            headers=csrf_headers,
            json={"expires_at": update_expiration.isoformat()},
        )
        assert updated.status_code == 200
        assert _response_expiration(updated.json()) == update_expiration
        assert asyncio.run(_read_expiration(isolated_database_url, user_id)) == update_expiration

        cleared = client.put(path, headers=csrf_headers, json={"expires_at": None})
        assert cleared.status_code == 200
        assert _response_expiration(cleared.json()) is None
        assert asyncio.run(_read_expiration(isolated_database_url, user_id)) is None

        restored = client.put(
            path,
            headers=csrf_headers,
            json={"expires_at": preserved_expiration.isoformat()},
        )
        assert restored.status_code == 200

        renamed = client.put(
            path,
            headers=csrf_headers,
            json={"username": f"{username}-renamed"},
        )
        assert renamed.status_code == 200
        assert _response_expiration(renamed.json()) == preserved_expiration
        assert asyncio.run(_read_expiration(isolated_database_url, user_id)) == preserved_expiration
