"""Integration coverage for database-owned chat streaming settings."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.infrastructure.database.config_models import SystemConfig
from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.dependencies import chat_usecase_dependencies as chat_dependencies
from filomesa.presentation.server_factory import create_app_factory
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.factories import make_http_test_client
from tests.integration.test_login_settings_composition import _create_login_user
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN

_UPDATED_CHAT_STREAMING = {"abort_persist_timeout_seconds": 17}


async def _read_persisted_chat_streaming(database_url: str) -> dict[str, Any]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            row = (await session.execute(select(SystemConfig))).scalar_one()
            return json.loads(row.config_json)["chat_streaming"]
    finally:
        await engine.dispose()


@pytest.mark.integration
def test_admin_chat_streaming_update_reaches_persistence_runtime_and_new_chat_request(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real admin route updates persistence and the next chat dependency snapshot."""
    admin_username, admin_password = asyncio.run(_create_login_user(isolated_database_url))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", TEST_RUNTIME_WRITE_TOKEN)
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", raising=False)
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
        assert (
            client.post(
                "/auth/login",
                data={"username": admin_username, "password": admin_password},
            ).status_code
            == 200
        )
        csrf_token = client.cookies[CSRF_COOKIE]
        headers = {str(AuthHeaderName.CSRF_TOKEN): csrf_token}

        old_settings = app.state.settings
        constructor = MagicMock(return_value=object())
        monkeypatch.setattr(chat_dependencies, "SendChatMessageUseCase", constructor)
        dependency_kwargs = {
            "uow": MagicMock(),
            "uow_factory": MagicMock(),
            "storage": MagicMock(),
            "provider_registry": MagicMock(),
            "settings": old_settings,
            "background_task_supervisor": None,
            "stream_registry": MagicMock(),
            "resource_supervisor": MagicMock(),
        }
        asyncio.run(chat_dependencies.get_send_chat_message_usecase(**dependency_kwargs))
        assert constructor.call_args.args[4] == 5

        response = client.put(
            "/api/admin/settings/chat/streaming",
            json=_UPDATED_CHAT_STREAMING,
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["chat_streaming"] == _UPDATED_CHAT_STREAMING
        assert await_read_persisted_chat_streaming(isolated_runtime_database_url) == _UPDATED_CHAT_STREAMING
        assert app.state.settings.chat_streaming.abort_persist_timeout_seconds == 17

        asyncio.run(
            chat_dependencies.get_send_chat_message_usecase(
                **{**dependency_kwargs, "settings": app.state.settings},
            )
        )
        assert constructor.call_args.args[4] == 17


def await_read_persisted_chat_streaming(database_url: str) -> dict[str, Any]:
    """Run the async raw database read from this synchronous integration test."""
    return asyncio.run(_read_persisted_chat_streaming(database_url))
