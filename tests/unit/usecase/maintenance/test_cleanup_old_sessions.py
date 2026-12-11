"""Tests for CleanupOldSessionsJob."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobStatus,
)
from filomesa.domain.value_objects.maintenance_settings import (
    CleanupOldSessionsExecutionSettings,
    MaintenanceExecutionSettings,
)
from filomesa.usecase.chat.delete_chat_session import DeleteChatSessionUseCase, DeleteChatSessionUseCaseResponse
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
)
from filomesa.usecase.maintenance import cleanup_old_sessions as cleanup_job_module
from filomesa.usecase.maintenance.cleanup_old_sessions import CleanupOldSessionsJob
from tests.unit.stubs.message_factory import make_user_message
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _context() -> MaintenanceJobContext:
    return MaintenanceJobContext(started_at=datetime(2026, 6, 26, tzinfo=UTC), maintenance_run_token="test-run")


def _session(*, days_old: int, user_id: uuid.UUID | None = None) -> ChatSession:
    return ChatSession(
        id=uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        title="stale",
        created_at=_context().started_at - timedelta(days=days_old),
        last_activity=_context().started_at - timedelta(days=days_old),
    )


def _job(
    uow: StubUnitOfWork,
    *,
    retention_days: int | None = 30,
    batch_limit: int = 100,
) -> CleanupOldSessionsJob:
    storage = AsyncMock(spec=MediaStorageInterface)
    return CleanupOldSessionsJob(
        uow_factory=lambda: uow,
        storage=storage,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_old_sessions=CleanupOldSessionsExecutionSettings(
                retention_days=retention_days,
                batch_limit=batch_limit,
            )
        ),
    )


def test_cleanup_old_sessions_job_name() -> None:
    """The job exposes a stable scheduler name."""
    assert _job(StubUnitOfWork()).name == "cleanup_old_sessions"


@pytest.mark.asyncio
async def test_cleanup_old_sessions_skips_when_retention_is_unset() -> None:
    """Job is non-destructive unless retention_days is configured."""
    uow = StubUnitOfWork()
    job = _job(uow, retention_days=None)

    result = await job.run(_context())

    assert result.status == MaintenanceJobStatus.SKIPPED
    assert result.processed_count == 0
    assert "retention_days" in (result.message or "")


@pytest.mark.asyncio
async def test_cleanup_old_sessions_deletes_stale_sessions_through_delete_usecase() -> None:
    """Stale sessions are deleted through the normal session delete path."""
    uow = StubUnitOfWork()
    stale = _session(days_old=45)
    fresh = _session(days_old=3)
    await uow.chat_session_command.create_session(stale)
    await uow.chat_session_command.create_session(fresh)
    job = _job(uow, retention_days=30)

    result = await job.run(_context())

    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 1
    assert result.error_count == 0
    assert await uow.chat_session_query.get_session_by_id(stale.id) is None
    assert await uow.chat_session_query.get_session_by_id(fresh.id) == fresh


@pytest.mark.asyncio
async def test_cleanup_old_sessions_requires_internal_item_outcome_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    """The maintenance caller policy is checked before item-level delete outcomes are interpreted."""
    uow = StubUnitOfWork()
    stale = _session(days_old=45)
    await uow.chat_session_command.create_session(stale)
    executor_spy = AsyncMock(
        spec=cleanup_job_module.execute_internal_item_outcome_policy,
        wraps=cleanup_job_module.execute_internal_item_outcome_policy,
    )
    monkeypatch.setattr(cleanup_job_module, "execute_internal_item_outcome_policy", executor_spy)
    job = _job(uow, retention_days=30)

    result = await job.run(_context())

    assert result.status == MaintenanceJobStatus.SUCCESS
    executor_spy.assert_awaited_once()
    await_args = executor_spy.await_args
    assert await_args is not None
    execution = await_args.args[0]
    assert execution.mutation_id == PersistedMutationId.MAINTENANCE_DELETE_SESSION


@pytest.mark.asyncio
async def test_cleanup_old_sessions_deletes_session_storage_through_delete_usecase() -> None:
    """The job uses DeleteChatSessionUseCase, including per-message storage cleanup."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    stale = _session(days_old=45, user_id=user_id)
    message = make_user_message("hello", session_id=stale.id, user_id=user_id)
    await uow.chat_session_command.create_session(stale)
    await uow.chat_message_command.add_session_message(stale.id, message)
    storage = AsyncMock(spec=MediaStorageInterface)
    job = CleanupOldSessionsJob(
        uow_factory=lambda: uow,
        storage=storage,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_old_sessions=CleanupOldSessionsExecutionSettings(retention_days=30, batch_limit=10)
        ),
    )

    result = await job.run(_context())

    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 1


@pytest.mark.asyncio
async def test_cleanup_old_sessions_applies_batch_limit() -> None:
    """One run only processes the configured batch limit."""
    uow = StubUnitOfWork()
    sessions = [_session(days_old=60) for _ in range(3)]
    for session in sessions:
        await uow.chat_session_command.create_session(session)
    job = _job(uow, retention_days=30, batch_limit=2)

    result = await job.run(_context())

    assert result.processed_count == 2
    assert result.error_count == 0
    assert result.message == "batch limit reached; more stale sessions may remain"
    remaining = [await uow.chat_session_query.get_session_by_id(session.id) for session in sessions]
    assert sum(session is not None for session in remaining) == 1


@pytest.mark.asyncio
async def test_cleanup_old_sessions_treats_not_found_race_as_processed() -> None:
    """A session deleted after listing is considered already handled."""
    uow = StubUnitOfWork()
    stale = _session(days_old=45)
    await uow.chat_session_command.create_session(stale)
    delete_usecase = AsyncMock(spec=DeleteChatSessionUseCase)
    delete_usecase.execute.side_effect = AppException(ChatErrorCode.SESSION_NOT_FOUND, "already deleted")
    job = CleanupOldSessionsJob(
        uow_factory=lambda: uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        delete_session_usecase_factory=lambda _uow: delete_usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_old_sessions=CleanupOldSessionsExecutionSettings(retention_days=30, batch_limit=10)
        ),
    )

    result = await job.run(_context())

    assert result.processed_count == 1
    assert result.error_count == 0
    request = delete_usecase.execute.await_args[0][0]
    assert request.expected_revision == stale.revision
    assert request.caller_kind == PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS


@pytest.mark.asyncio
async def test_cleanup_old_sessions_counts_unsuccessful_delete_response() -> None:
    """A false delete response is recorded as an item-level error."""
    uow = StubUnitOfWork()
    stale = _session(days_old=45)
    await uow.chat_session_command.create_session(stale)
    delete_usecase = AsyncMock(spec=DeleteChatSessionUseCase)
    delete_usecase.execute.return_value = DeleteChatSessionUseCaseResponse(
        success=False,
        evidence=make_persisted_mutation_evidence(
            session_id=stale.id,
            session_revision=stale.revision,
            mutation_id=PersistedMutationId.DELETE_SESSION,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_DELETE_API,
        ),
    )
    job = CleanupOldSessionsJob(
        uow_factory=lambda: uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        delete_session_usecase_factory=lambda _uow: delete_usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_old_sessions=CleanupOldSessionsExecutionSettings(retention_days=30, batch_limit=10)
        ),
    )

    result = await job.run(_context())

    assert result.processed_count == 1
    assert result.error_count == 1
    request = delete_usecase.execute.await_args[0][0]
    assert request.expected_revision == stale.revision


@pytest.mark.asyncio
async def test_cleanup_old_sessions_counts_non_not_found_app_exception() -> None:
    """Application errors other than not found are counted without failing the whole job."""
    uow = StubUnitOfWork()
    stale = _session(days_old=45)
    await uow.chat_session_command.create_session(stale)
    delete_usecase = AsyncMock(spec=DeleteChatSessionUseCase)
    delete_usecase.execute.side_effect = AppException(ChatErrorCode.GENERAL, "failed")
    job = CleanupOldSessionsJob(
        uow_factory=lambda: uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        delete_session_usecase_factory=lambda _uow: delete_usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_old_sessions=CleanupOldSessionsExecutionSettings(retention_days=30, batch_limit=10)
        ),
    )

    result = await job.run(_context())

    assert result.processed_count == 0
    assert result.error_count == 1


@pytest.mark.asyncio
async def test_cleanup_old_sessions_counts_unexpected_item_exception() -> None:
    """Unexpected per-item errors are counted and isolated."""
    uow = StubUnitOfWork()
    stale = _session(days_old=45)
    await uow.chat_session_command.create_session(stale)
    delete_usecase = AsyncMock(spec=DeleteChatSessionUseCase)
    delete_usecase.execute.side_effect = RuntimeError("storage unavailable")
    job = CleanupOldSessionsJob(
        uow_factory=lambda: uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        delete_session_usecase_factory=lambda _uow: delete_usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_old_sessions=CleanupOldSessionsExecutionSettings(retention_days=30, batch_limit=10)
        ),
    )

    result = await job.run(_context())

    assert result.processed_count == 0
    assert result.error_count == 1
