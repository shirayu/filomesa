"""Production maintenance composition coverage for protected session deletion."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.maintenance import MaintenanceJobContext
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.user_models import User
from filomesa.infrastructure.database.workflow_models import WorkflowExecution, WorkflowExecutionStep
from filomesa.presentation.maintenance_jobs import _create_maintenance_runtime_write_uow_factory
from filomesa.usecase.maintenance import CleanupOldSessionsJob
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_epoch_test_support import (
    CURRENT_TOKEN,
    RuntimeWriteEpochTestIds,
    prepare_epoch_database,
)


async def _seed_old_protected_session(database_url: str) -> RuntimeWriteEpochTestIds:
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            _, ids = await prepare_epoch_database(connection)
            await connection.execute(
                text("UPDATE chat_sessions SET last_activity = now() - interval '2 days' WHERE id = :session_id"),
                {"session_id": ids.session},
            )
            return ids
    finally:
        await engine.dispose()


async def _read_protected_rows(database_url: str, ids: RuntimeWriteEpochTestIds) -> dict[str, bool]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            return {
                "user": await session.get(User, ids.user) is not None,
                "session": await session.get(ChatSession, ids.session) is not None,
                "message": await session.get(ChatMessage, ids.message) is not None,
                "execution": await session.get(WorkflowExecution, ids.execution) is not None,
                "step": await session.get(WorkflowExecutionStep, (ids.execution, 0)) is not None,
                "settlement": await session.get(ChatSessionSettlementModel, ids.session) is not None,
                "action": await session.get(DurableChatActionModel, ids.action) is not None,
            }
    finally:
        await engine.dispose()


@pytest.mark.integration
def test_cleanup_old_sessions_deletes_protected_data_with_maintenance_runtime_capability(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
) -> None:
    ids = asyncio.run(_seed_old_protected_session(isolated_database_url))
    assert asyncio.run(_read_protected_rows(isolated_database_url, ids)) == {
        "user": True,
        "session": True,
        "message": True,
        "execution": True,
        "step": True,
        "settlement": True,
        "action": True,
    }

    app = FastAPI()
    app.state.db_manager = DatabaseManager(isolated_runtime_database_url)
    app.state.settings = SimpleNamespace(
        runtime_write=SimpleNamespace(epoch_token=SecretStr(CURRENT_TOKEN)),
    )
    storage = FakeMediaStorage()
    job = CleanupOldSessionsJob(
        uow_factory=_create_maintenance_runtime_write_uow_factory(app),
        storage=storage,
        execution_settings_factory=lambda: MaintenanceExecutionSettings.model_validate(
            {"cleanup_old_sessions": {"batch_limit": 10, "retention_days": 1}}
        ),
    )

    async def run_and_close():
        try:
            return await job.run(
                MaintenanceJobContext(
                    started_at=datetime.now(UTC),
                    maintenance_run_token="maintenance-runtime-test",
                )
            )
        finally:
            await app.state.db_manager.close()

    result = asyncio.run(run_and_close())

    assert result.processed_count == 1
    assert result.error_count == 0
    assert asyncio.run(_read_protected_rows(isolated_database_url, ids)) == {
        "user": True,
        "session": False,
        "message": False,
        "execution": False,
        "step": False,
        "settlement": False,
        "action": False,
    }
