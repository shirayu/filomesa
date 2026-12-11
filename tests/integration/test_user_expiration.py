"""Real PostgreSQL coverage for browser-check user expiration and cleanup."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobResult
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.domain.value_objects.media_object_key import MediaObjectPrefix
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.repositories.database_clock import DatabaseClockRepository
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.database.user_models import User
from filomesa.infrastructure.database.workflow_models import WorkflowExecution, WorkflowExecutionStep
from filomesa.presentation.maintenance_jobs import _create_browser_check_cleanup_runtime_write_uow_factory
from filomesa.usecase.maintenance.user_expiration import CleanupExpiredBrowserCheckUsersJob
from filomesa.usecase.user_expiration import CleanupExpiredBrowserCheckUsersUseCase
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import DatabaseIdentityTestCredentials
from tests.integration.runtime_write_epoch_test_support import (
    CURRENT_TOKEN,
    RuntimeWriteEpochTestIds,
    prepare_epoch_database,
)


def _username(label: str) -> str:
    from uuid import uuid4

    return f"{label}-{uuid4().hex[:8]}"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_user_expiration_round_trips_nullable_value_and_uses_database_boundary(
    isolated_database_url: str,
) -> None:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with AsyncSession(engine) as session:
            repository = UserRepository(session)
            now = await DatabaseClockRepository(session).get_now()
            null_user = await repository.create_user(_username("browser-check-null"), None)
            past_user = await repository.create_user(
                _username("browser-check-past"), None, expires_at=now - timedelta(minutes=1)
            )
            boundary_user = await repository.create_user(_username("browser-check-boundary"), None, expires_at=now)
            future_user = await repository.create_user(
                _username("browser-check-future"), None, expires_at=now + timedelta(minutes=1)
            )
            other_prefix_user = await repository.create_user(
                _username("manual-ui-check-past"), None, expires_at=now - timedelta(minutes=1)
            )
            await session.commit()

        async with AsyncSession(engine) as session:
            null_row = await session.get(User, null_user.id)
            assert null_row is not None
            assert null_row.expires_at is None

            candidates = await UserRepository(session).list_expired_browser_check_users_for_update(now=now, limit=10)
            assert [user.id for user in candidates] == [past_user.id, boundary_user.id]
            assert future_user.id not in {user.id for user in candidates}
            assert other_prefix_user.id not in {user.id for user in candidates}
            await session.rollback()
    finally:
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_expired_user_candidates_skip_locked_rows(
    isolated_database_url: str,
) -> None:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with AsyncSession(engine) as session:
            now = await DatabaseClockRepository(session).get_now()
            await UserRepository(session).create_user(
                _username("browser-check-locked"), None, expires_at=now - timedelta(minutes=1)
            )
            await session.commit()

        first = SqlAlchemyUnitOfWork(lambda: AsyncSession(engine))
        second = SqlAlchemyUnitOfWork(lambda: AsyncSession(engine))
        async with first, second:
            first_now = await first.database_clock.get_now()
            first_candidates = await first.expired_browser_check_user.list_expired_browser_check_users_for_update(
                now=first_now, limit=1
            )
            assert len(first_candidates) == 1

            second_now = await second.database_clock.get_now()
            second_candidates = await second.expired_browser_check_user.list_expired_browser_check_users_for_update(
                now=second_now, limit=1
            )
            assert second_candidates == []
            await first.rollback()
            await second.rollback()
    finally:
        await engine.dispose()


async def _seed_expired_protected_user(database_url: str) -> RuntimeWriteEpochTestIds:
    engine = create_async_engine(database_url, hide_parameters=True)
    try:
        async with engine.begin() as connection:
            _, ids = await prepare_epoch_database(connection)
            await connection.execute(
                text(
                    """
                    UPDATE users
                    SET username = :username, expires_at = CURRENT_TIMESTAMP - INTERVAL '1 minute'
                    WHERE id = :user_id
                    """
                ),
                {"username": _username("browser-check-expired"), "user_id": ids.user},
            )
            return ids
    finally:
        await engine.dispose()


async def _protected_rows_exist(database_url: str, ids: RuntimeWriteEpochTestIds) -> dict[str, bool]:
    engine = create_async_engine(database_url, hide_parameters=True)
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


class ToggleFailureStorage(FakeMediaStorage):
    """Storage fake whose failure can be removed to verify retry behavior."""

    def __init__(self, *, fail: bool) -> None:
        super().__init__()
        self.fail = fail

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        if self.fail:
            raise OSError("storage unavailable")
        await super().delete_prefix(prefix)


async def _run_cleanup(
    database_url: str,
    storage: FakeMediaStorage,
    credentials: DatabaseIdentityTestCredentials,
) -> MaintenanceJobResult:
    app = FastAPI()
    app.state.db_manager = DatabaseManager(credentials.runtime_url(database_url))
    app.state.settings = SimpleNamespace(runtime_write=SimpleNamespace(epoch_token=SecretStr(CURRENT_TOKEN)))
    job = CleanupExpiredBrowserCheckUsersJob(
        usecase_factory=lambda: CleanupExpiredBrowserCheckUsersUseCase(
            uow_factory=_create_browser_check_cleanup_runtime_write_uow_factory(app), storage=storage
        ),
        execution_settings_factory=lambda: MaintenanceExecutionSettings.model_validate(
            {"cleanup_expired_browser_check_users": {"batch_size": 1}}
        ),
    )
    try:
        return await job.run(
            MaintenanceJobContext(
                started_at=datetime.now(UTC),
                maintenance_run_token="expiration-test",
            )
        )
    finally:
        await app.state.db_manager.close()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_expired_user_cleanup_deletes_storage_and_protected_rows(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    ids = await _seed_expired_protected_user(isolated_database_url)
    storage = ToggleFailureStorage(fail=False)
    storage.objects[f"media/{ids.user}/messages/object"] = b"payload"
    assert await _protected_rows_exist(isolated_database_url, ids) == {
        "user": True,
        "session": True,
        "message": True,
        "execution": True,
        "step": True,
        "settlement": True,
        "action": True,
    }

    result = await _run_cleanup(isolated_database_url, storage, database_identity_test_credentials)

    assert result.processed_count == 1
    assert result.error_count == 0
    assert not storage.contains_prefix(MediaKeyBuilder.user_prefix(ids.user))
    assert await _protected_rows_exist(isolated_database_url, ids) == {
        "user": False,
        "session": False,
        "message": False,
        "execution": False,
        "step": False,
        "settlement": False,
        "action": False,
    }


@pytest.mark.integration
@pytest.mark.asyncio
async def test_expired_user_cleanup_rolls_back_storage_failure_for_retry(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    ids = await _seed_expired_protected_user(isolated_database_url)
    storage = ToggleFailureStorage(fail=True)

    failed = await _run_cleanup(isolated_database_url, storage, database_identity_test_credentials)
    assert failed.processed_count == 0
    assert failed.error_count == 1
    assert failed.summary is not None
    assert failed.summary.deleted_count == 0
    assert (await _protected_rows_exist(isolated_database_url, ids))["user"] is True

    storage.fail = False
    retried = await _run_cleanup(isolated_database_url, storage, database_identity_test_credentials)
    assert retried.processed_count == 1
    assert retried.error_count == 0
    assert retried.summary is not None
    assert retried.summary.deleted_count == 1
    assert (await _protected_rows_exist(isolated_database_url, ids))["user"] is False
