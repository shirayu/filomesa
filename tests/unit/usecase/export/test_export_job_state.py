"""Transaction ownership for export-job runner state operations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.chat_session_list_query import ChatSessionListQueryRepositoryInterface
from filomesa.domain.repositories.database_clock import DatabaseClockInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionSort
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.export.export_job_state import (
    CancelExportJobUseCase,
    DeleteExportJobUseCase,
    ExportJobStateUseCase,
    GetExportJobUseCase,
)
from tests.unit.stubs.export_job_repository import StubExportJobRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _mock(spec: type[object], **kwargs: Any) -> AsyncMock:
    return AsyncMock(spec=spec, **kwargs)


class _ExportJobStateUnitOfWork(StubUnitOfWork):
    def __init__(self) -> None:
        super().__init__()
        self._export_job_list = StubExportJobRepository()
        self._export_job_cancellation = StubExportJobRepository()
        self._export_job_deletion = StubExportJobRepository()
        self._export_job_cancellation_recovery = StubExportJobRepository()


@pytest.mark.asyncio
async def test_runner_state_commands_delegate_and_commit_owned_transactions(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    storage_key = MediaObjectKey.parse(f"exports/{job_id}.zip")
    session = ChatSession(id=uuid.uuid4(), user_id=user_id)

    claim_job = _mock(StubExportJobRepository, return_value=True)
    heartbeat_job = _mock(StubExportJobRepository, return_value=False)
    finalize_cancelled_job = _mock(StubExportJobRepository, return_value=True)
    get_job = _mock(StubExportJobRepository, return_value=None)
    list_user_sessions = _mock(ChatSessionListQueryRepositoryInterface, return_value=[session])
    finish_job = _mock(StubExportJobRepository, return_value=True)
    fail_running_job = _mock(StubExportJobRepository, return_value=False)
    reconcile_stale_jobs = _mock(StubExportJobRepository, return_value=3)
    commit = _mock(UnitOfWorkInterface)

    monkeypatch.setattr(uow.export_job_lifecycle, "claim_job", claim_job)
    monkeypatch.setattr(uow.export_job_lifecycle, "heartbeat_job", heartbeat_job)
    monkeypatch.setattr(uow.export_job_lifecycle, "finalize_cancelled_job", finalize_cancelled_job)
    monkeypatch.setattr(uow.export_job_query, "get_job", get_job)
    monkeypatch.setattr(uow.chat_session_list_query, "list_user_sessions", list_user_sessions)
    monkeypatch.setattr(uow.export_job_lifecycle, "finish_job", finish_job)
    monkeypatch.setattr(uow.export_job_lifecycle, "fail_running_job", fail_running_job)
    monkeypatch.setattr(uow.export_job_recovery, "reconcile_stale_jobs", reconcile_stale_jobs)
    monkeypatch.setattr(uow, "commit", commit)
    state = ExportJobStateUseCase(lambda: uow)

    assert await state.claim(job_id) is True
    assert await state.heartbeat(job_id) is False
    assert await state.is_cancel_requested(job_id, user_id) is False
    assert await state.finalize_cancelled(job_id) is True
    assert await state.get_owned(job_id, user_id) is None
    assert await state.list_sessions(user_id, offset=20, limit=10) == [session]
    assert (
        await state.finish(
            job_id,
            error=ExportJobOutcomeCode.TOTAL_SIZE_LIMIT_REACHED,
            storage_key=storage_key,
        )
        is True
    )
    assert await state.fail(job_id, ExportJobOutcomeCode.PROCESSING_FAILED) is False
    assert await state.reconcile_stale_jobs(60) == 3

    claim_job.assert_awaited_once_with(job_id)
    heartbeat_job.assert_awaited_once_with(job_id)
    assert get_job.await_count == 2
    get_job.assert_any_await(job_id, user_id)
    finalize_cancelled_job.assert_awaited_once_with(job_id)
    list_user_sessions.assert_awaited_once_with(
        user_id,
        offset=20,
        limit=10,
        sort=ChatSessionSort.CREATED_AT_ASC,
    )
    finish_job.assert_awaited_once_with(
        job_id,
        error=ExportJobOutcomeCode.TOTAL_SIZE_LIMIT_REACHED,
        storage_key=storage_key,
    )
    fail_running_job.assert_awaited_once_with(job_id, ExportJobOutcomeCode.PROCESSING_FAILED)
    reconcile_stale_jobs.assert_awaited_once_with(60)
    assert commit.await_count == 6


@pytest.mark.asyncio
async def test_cancel_active_job_commits_cancel_request(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    job = ExportJobRecord(
        id=job_id,
        user_id=user_id,
        status=ExportJobStatus.RUNNING,
        created_at=datetime.now(UTC),
        retention_seconds=3600,
        archive_size_limit_bytes=1024,
    )
    get_job = _mock(StubExportJobRepository, return_value=job)
    request_cancel = _mock(StubExportJobRepository, return_value=True)
    get_now = _mock(DatabaseClockInterface, return_value=datetime.now(UTC))
    commit = _mock(UnitOfWorkInterface)
    monkeypatch.setattr(uow.export_job_cancellation, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_cancellation, "request_cancel", request_cancel)
    monkeypatch.setattr(uow.database_clock, "get_now", get_now)
    monkeypatch.setattr(uow, "commit", commit)

    result = await CancelExportJobUseCase(uow).execute(job_id=job_id, user_id=user_id)

    assert result == (job.model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED}), True)
    get_job.assert_awaited_once_with(job_id, user_id)
    request_cancel.assert_awaited_once_with(job_id, user_id)
    commit.assert_awaited_once_with()


def _record(
    user_id: UserId,
    *,
    status: ExportJobStatus = ExportJobStatus.DONE,
    expires_at: datetime | None = None,
    storage_key: MediaObjectKey | None = None,
) -> ExportJobRecord:
    return ExportJobRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        status=status,
        created_at=datetime.now(UTC) - timedelta(minutes=1),
        expires_at=expires_at,
        storage_key=storage_key,
        retention_seconds=3600,
        archive_size_limit_bytes=1024,
    )


@pytest.mark.asyncio
async def test_get_export_job_filters_missing_and_expired_records(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    job_id = uuid.uuid4()
    now = datetime.now(UTC)
    live_job = _record(user_id, expires_at=now + timedelta(seconds=1))
    expired = _record(user_id, expires_at=now)
    query_job = _mock(StubExportJobRepository, side_effect=[live_job, None, expired, expired])
    reconcile = _mock(StubExportJobRepository, return_value=True)
    get_now = _mock(DatabaseClockInterface, return_value=now)
    commit = _mock(UnitOfWorkInterface)
    monkeypatch.setattr(uow.export_job_query, "get_job", query_job)
    monkeypatch.setattr(uow.export_job_query, "reconcile_job", reconcile)
    monkeypatch.setattr(uow.database_clock, "get_now", get_now)
    monkeypatch.setattr(uow, "commit", commit)
    usecase = GetExportJobUseCase(uow)

    assert await usecase.get_status(job_id=job_id, user_id=user_id, stale_after_seconds=90) is None
    assert await usecase.get_status(job_id=job_id, user_id=user_id, stale_after_seconds=90) is None

    assert query_job.await_count == 4
    query_job.assert_any_await(job_id, user_id)
    reconcile.assert_awaited_with(job_id, 90)
    assert commit.await_count == 2


@pytest.mark.asyncio
async def test_get_download_filters_missing_and_expired_records(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    job_id = uuid.uuid4()
    now = datetime.now(UTC)
    expired = _record(user_id, expires_at=now)
    query_job = _mock(StubExportJobRepository, side_effect=[None, expired])
    get_now = _mock(DatabaseClockInterface, return_value=now)
    monkeypatch.setattr(uow.export_job_query, "get_job", query_job)
    monkeypatch.setattr(uow.database_clock, "get_now", get_now)

    usecase = GetExportJobUseCase(uow)
    assert await usecase.get_download(job_id=job_id, user_id=user_id) is None
    assert await usecase.get_download(job_id=job_id, user_id=user_id) is None
    assert query_job.await_count == 2


@pytest.mark.asyncio
async def test_list_export_jobs_returns_next_offset_only_for_full_page(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    jobs = [_record(user_id) for _ in range(3)]
    count_jobs = _mock(StubExportJobRepository, return_value=8)
    list_jobs = _mock(StubExportJobRepository, side_effect=[jobs, jobs[:2]])
    monkeypatch.setattr(uow.export_job_list, "count_jobs", count_jobs)
    monkeypatch.setattr(uow.export_job_list, "list_jobs", list_jobs)

    usecase = GetExportJobUseCase(uow)
    assert await usecase.list_jobs(user_id=user_id, offset=5, limit=2) == (jobs[:2], 7, 8)
    assert await usecase.list_jobs(user_id=user_id, offset=5, limit=2) == (jobs[:2], None, 8)
    assert list_jobs.await_count == 2
    list_jobs.assert_any_await(user_id, offset=5, limit=3)


@pytest.mark.asyncio
async def test_cancel_is_idempotent_for_cancelled_jobs_and_rejects_terminal_jobs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    job_id = uuid.uuid4()
    now = datetime.now(UTC)
    requested = _record(user_id, status=ExportJobStatus.CANCEL_REQUESTED)
    cancelled = _record(user_id, status=ExportJobStatus.CANCELLED)
    done = _record(user_id, status=ExportJobStatus.DONE)
    get_job = _mock(StubExportJobRepository, side_effect=[requested, cancelled, done])
    request_cancel = _mock(StubExportJobRepository, return_value=True)
    monkeypatch.setattr(uow.export_job_cancellation, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_cancellation, "request_cancel", request_cancel)
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=now))
    usecase = CancelExportJobUseCase(uow)

    assert await usecase.execute(job_id=job_id, user_id=user_id) == (requested, False)
    assert await usecase.execute(job_id=job_id, user_id=user_id) == (cancelled, False)
    with pytest.raises(AppException) as error:
        await usecase.execute(job_id=job_id, user_id=user_id)

    assert error.value.error_code == ChatErrorCode.EXPORT_JOB_STATE_CONFLICT
    request_cancel.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_race_returns_missing_when_job_disappears(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    job = _record(user_id, status=ExportJobStatus.RUNNING)
    get_job = _mock(StubExportJobRepository, side_effect=[job, None])
    request_cancel = _mock(StubExportJobRepository, return_value=False)
    monkeypatch.setattr(uow.export_job_cancellation, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_cancellation, "request_cancel", request_cancel)
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=datetime.now(UTC)))

    assert await CancelExportJobUseCase(uow).execute(job_id=job.id, user_id=job.user_id) is None


@pytest.mark.asyncio
async def test_cancel_returns_missing_for_absent_and_expired_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    expired = _record(user_id, status=ExportJobStatus.PENDING, expires_at=now)
    get_job = _mock(StubExportJobRepository, side_effect=[None, expired])
    request_cancel = _mock(StubExportJobRepository)
    monkeypatch.setattr(uow.export_job_cancellation, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_cancellation, "request_cancel", request_cancel)
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=now))

    usecase = CancelExportJobUseCase(uow)
    assert await usecase.execute(job_id=uuid.uuid4(), user_id=user_id) is None
    assert await usecase.execute(job_id=expired.id, user_id=user_id) is None
    request_cancel.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_race_returns_idempotent_state_or_conflict(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    running = _record(user_id, status=ExportJobStatus.RUNNING)
    requested = _record(user_id, status=ExportJobStatus.CANCEL_REQUESTED)
    completed = _record(user_id, status=ExportJobStatus.DONE)
    get_job = _mock(StubExportJobRepository, side_effect=[running, requested, running, completed])
    request_cancel = _mock(StubExportJobRepository, return_value=False)
    monkeypatch.setattr(uow.export_job_cancellation, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_cancellation, "request_cancel", request_cancel)
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=now))
    usecase = CancelExportJobUseCase(uow)

    assert await usecase.execute(job_id=running.id, user_id=user_id) == (requested, False)
    with pytest.raises(AppException) as conflict:
        await usecase.execute(job_id=running.id, user_id=user_id)
    assert conflict.value.error_code == ChatErrorCode.EXPORT_JOB_STATE_CONFLICT


@pytest.mark.asyncio
async def test_delete_terminal_export_removes_archive_before_committing(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    job = _record(user_id, storage_key=MediaObjectKey.parse("exports/archive.zip"))
    get_job = _mock(StubExportJobRepository, return_value=job)
    delete_record = _mock(StubExportJobRepository, return_value=True)
    delete_storage = _mock(MediaStorageInterface)
    commit = _mock(UnitOfWorkInterface)
    events: list[str] = []

    async def record_storage_delete(*_args: object, **_kwargs: object) -> None:
        events.append("storage_delete")

    async def record_row_delete(*_args: object, **_kwargs: object) -> bool:
        events.append("row_delete")
        return True

    async def record_commit(*_args: object, **_kwargs: object) -> None:
        events.append("commit")

    delete_storage.side_effect = record_storage_delete
    delete_record.side_effect = record_row_delete
    commit.side_effect = record_commit
    monkeypatch.setattr(uow.export_job_deletion, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_deletion, "delete_terminal_job", delete_record)
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=datetime.now(UTC)))
    monkeypatch.setattr(uow, "commit", commit)
    storage = _mock(MediaStorageInterface)
    storage.delete = delete_storage

    assert await DeleteExportJobUseCase(uow, storage).execute(job_id=job.id, user_id=user_id) is True
    delete_storage.assert_awaited_once_with(job.storage_key)
    delete_record.assert_awaited_once_with(job.id, user_id)
    commit.assert_awaited_once_with()
    assert events == ["storage_delete", "row_delete", "commit"]


@pytest.mark.asyncio
async def test_delete_cancelled_export_uses_deterministic_archive_key(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    job = _record(user_id, status=ExportJobStatus.CANCELLED)
    delete_storage = _mock(MediaStorageInterface)
    monkeypatch.setattr(uow.export_job_deletion, "get_job", _mock(StubExportJobRepository, return_value=job))
    monkeypatch.setattr(
        uow.export_job_deletion,
        "delete_terminal_job",
        _mock(StubExportJobRepository, return_value=False),
    )
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=datetime.now(UTC)))
    storage = _mock(MediaStorageInterface)
    storage.delete = delete_storage

    assert await DeleteExportJobUseCase(uow, storage).execute(job_id=job.id, user_id=user_id) is False
    delete_storage.assert_awaited_once_with(MediaObjectKey.parse(f"exports/{job.id}.zip"))


@pytest.mark.asyncio
async def test_delete_returns_missing_for_absent_or_expired_job_and_skips_absent_archive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    expired = _record(user_id, expires_at=now)
    completed_without_archive = _record(user_id, status=ExportJobStatus.DONE)
    get_job = _mock(StubExportJobRepository, side_effect=[None, expired, completed_without_archive])
    delete_record = _mock(StubExportJobRepository, return_value=False)
    delete_storage = _mock(MediaStorageInterface)
    commit = _mock(UnitOfWorkInterface)
    monkeypatch.setattr(uow.export_job_deletion, "get_job", get_job)
    monkeypatch.setattr(uow.export_job_deletion, "delete_terminal_job", delete_record)
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=now))
    monkeypatch.setattr(uow, "commit", commit)
    storage = _mock(MediaStorageInterface)
    storage.delete = delete_storage
    usecase = DeleteExportJobUseCase(uow, storage)

    assert await usecase.execute(job_id=uuid.uuid4(), user_id=user_id) is None
    assert await usecase.execute(job_id=expired.id, user_id=user_id) is None
    assert await usecase.execute(job_id=completed_without_archive.id, user_id=user_id) is False
    delete_storage.assert_not_awaited()
    delete_record.assert_awaited_once_with(completed_without_archive.id, user_id)
    commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_active_job_rejects_and_maps_storage_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = _ExportJobStateUnitOfWork()
    user_id = uuid.uuid4()
    active = _record(user_id, status=ExportJobStatus.RUNNING)
    monkeypatch.setattr(uow.export_job_deletion, "get_job", _mock(StubExportJobRepository, return_value=active))
    monkeypatch.setattr(uow.database_clock, "get_now", _mock(DatabaseClockInterface, return_value=datetime.now(UTC)))
    with pytest.raises(AppException) as active_error:
        await DeleteExportJobUseCase(uow, _mock(MediaStorageInterface)).execute(job_id=active.id, user_id=user_id)
    assert active_error.value.error_code == ChatErrorCode.EXPORT_JOB_STATE_CONFLICT

    archive = MediaObjectKey.parse("exports/failing.zip")
    terminal = _record(user_id, storage_key=archive)
    monkeypatch.setattr(uow.export_job_deletion, "get_job", _mock(StubExportJobRepository, return_value=terminal))
    storage = _mock(MediaStorageInterface)
    storage.delete.side_effect = RuntimeError("storage unavailable")
    delete_record = _mock(StubExportJobRepository, return_value=True)
    commit = _mock(UnitOfWorkInterface)
    monkeypatch.setattr(uow.export_job_deletion, "delete_terminal_job", delete_record)
    monkeypatch.setattr(uow, "commit", commit)
    with pytest.raises(AppException) as storage_error:
        await DeleteExportJobUseCase(uow, storage).execute(job_id=terminal.id, user_id=user_id)
    assert storage_error.value.error_code == MediaErrorCode.STORAGE_ERROR
    delete_record.assert_not_awaited()
    commit.assert_not_awaited()

    storage.delete.side_effect = AppException(MediaErrorCode.STORAGE_ERROR, "storage failed")
    with pytest.raises(AppException) as original_error:
        await DeleteExportJobUseCase(uow, storage).execute(job_id=terminal.id, user_id=user_id)
    assert original_error.value.error_code == MediaErrorCode.STORAGE_ERROR
    assert original_error.value.message == "storage failed"
