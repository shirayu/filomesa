"""Production-composition integration coverage for protected admin deletion."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.user_models import User
from filomesa.infrastructure.database.workflow_models import WorkflowExecution, WorkflowExecutionStep
from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
)
from filomesa.presentation.server_factory import create_app_factory
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.factories import make_http_test_client
from tests.integration.runtime_write_epoch_test_support import RuntimeWriteEpochTestIds, prepare_epoch_database
from tests.integration.test_login_settings_composition import _create_login_user


async def _seed_protected_graph(database_url: str) -> RuntimeWriteEpochTestIds:
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            _, ids = await prepare_epoch_database(connection)
            return ids
    finally:
        await engine.dispose()


async def _protected_graph_exists(database_url: str, ids: RuntimeWriteEpochTestIds) -> dict[str, bool]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            return {
                "user": (await session.get(User, ids.user)) is not None,
                "chat_session": (await session.get(ChatSession, ids.session)) is not None,
                "chat_message": (await session.get(ChatMessage, ids.message)) is not None,
                "workflow_execution": (await session.get(WorkflowExecution, ids.execution)) is not None,
                "workflow_execution_step": (await session.get(WorkflowExecutionStep, (ids.execution, 0))) is not None,
                "chat_session_settlement": (await session.get(ChatSessionSettlementModel, ids.session)) is not None,
                "durable_chat_action": (await session.get(DurableChatActionModel, ids.action)) is not None,
            }
    finally:
        await engine.dispose()


def _configure_runtime_app(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    monkeypatch.setenv("FILOMESA_DATABASE_URL", database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "current-runtime-write-token-00000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")


@pytest.mark.integration
def test_admin_delete_uses_runtime_composition_and_version_fence(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin_username, admin_password = asyncio.run(_create_login_user(isolated_database_url))
    ids = asyncio.run(_seed_protected_graph(isolated_database_url))
    expected_graph = {
        "user": True,
        "chat_session": True,
        "chat_message": True,
        "workflow_execution": True,
        "workflow_execution_step": True,
        "chat_session_settlement": True,
        "durable_chat_action": True,
    }
    assert asyncio.run(_protected_graph_exists(isolated_database_url, ids)) == expected_graph

    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)
    app = create_app_factory()

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.delete_prefix",
            new=AsyncMock(),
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
        csrf_headers = {str(AuthHeaderName.CSRF_TOKEN): csrf_token}
        path = f"/api/admin/users/{ids.user}"

        mismatch = client.delete(path, headers=csrf_headers)
        assert mismatch.status_code == 409
        assert asyncio.run(_protected_graph_exists(isolated_database_url, ids)) == expected_graph

        delete_headers = {
            **csrf_headers,
            RUNTIME_CONTRACT_VERSION_HEADER: "1",
        }
        deleted = client.delete(path, headers=delete_headers)
        assert deleted.status_code == 204

    assert asyncio.run(_protected_graph_exists(isolated_database_url, ids)) == dict.fromkeys(expected_graph, False)
