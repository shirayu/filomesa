"""Tests for expired export archive cleanup."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from filomesa.domain.value_objects.export_job import ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import ExportJobId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.export.cleanup_expired_archives import (
    CleanupExpiredExportArchivesUseCase,
    CleanupExpiredExportArchivesUseCaseRequest,
)
from tests.fakes.media_storage import FakeMediaStorage


class _RepositoryStub:
    def __init__(self, jobs: list[ExportJobRecord], *, delete_result: bool = True) -> None:
        self.jobs = jobs
        self.delete_result = delete_result
        self.deleted_job_ids: list[ExportJobId] = []

    async def list_expired_jobs(self, limit: int) -> list[ExportJobRecord]:
        return self.jobs[:limit]

    async def delete_expired_job(self, job_id: ExportJobId) -> bool:
        self.deleted_job_ids.append(job_id)
        return self.delete_result


class _UnitOfWorkStub:
    def __init__(self, repository: _RepositoryStub) -> None:
        self.export_job_query = repository
        self.export_job_lifecycle = repository

    async def __aenter__(self) -> _UnitOfWorkStub:
        return self

    async def __aexit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        del exc_type, exc_value, traceback

    async def commit(self) -> None:
        pass


class _CancellationRecoveryStub:
    def __init__(self, jobs: list[ExportJobRecord], *, finalize_result: bool = True) -> None:
        self.jobs = jobs
        self.finalize_result = finalize_result
        self.finalized_job_ids: list[ExportJobId] = []

    async def list_cancel_requested_jobs(self, limit: int) -> list[ExportJobRecord]:
        return self.jobs[:limit]

    async def finalize_cancelled_job(self, job_id: ExportJobId) -> bool:
        self.finalized_job_ids.append(job_id)
        return self.finalize_result


class _CancellationRecoveryUnitOfWorkStub(_UnitOfWorkStub):
    def __init__(self, repository: _RepositoryStub, recovery: _CancellationRecoveryStub) -> None:
        super().__init__(repository)
        self.export_job_cancellation_recovery = recovery


def _record(job_id: str, storage_key: str | None, expires_at: datetime) -> ExportJobRecord:
    now = datetime.now(UTC)
    return ExportJobRecord(
        id=UUID(job_id),
        user_id=UUID("00000000-0000-0000-0000-000000000001"),
        status=ExportJobStatus.DONE,
        created_at=now - timedelta(days=2),
        completed_at=now - timedelta(days=1),
        storage_key=MediaObjectKey(storage_key) if storage_key is not None else None,
        expires_at=expires_at,
        retention_seconds=86400,
        archive_size_limit_bytes=2_147_483_648,
    )


@pytest.mark.asyncio
async def test_expired_archives_delete_storage_then_database_record() -> None:
    now = datetime.now(UTC)
    expired = _record(
        "00000000-0000-0000-0000-000000000010",
        "exports/expired.zip",
        now - timedelta(seconds=1),
    )
    unexpired = _record(
        "00000000-0000-0000-0000-000000000011",
        "exports/unexpired.zip",
        now + timedelta(hours=1),
    )
    repository = _RepositoryStub([expired])
    units = [_UnitOfWorkStub(repository) for _ in range(2)]
    storage = FakeMediaStorage()
    storage.objects["exports/expired.zip"] = b"expired"
    storage.objects["exports/unexpired.zip"] = b"unexpired"

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: units.pop(0),  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=storage,
    )
    result = await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest(batch_size=10))

    assert result.candidate_count == 1
    assert result.deleted_count == 1
    assert result.error_count == 0
    assert repository.deleted_job_ids == [expired.id]
    assert not storage.contains("exports/expired.zip")
    assert storage.contains("exports/unexpired.zip")
    assert unexpired.id not in repository.deleted_job_ids


@pytest.mark.asyncio
async def test_failed_storage_delete_keeps_database_record() -> None:
    expired = _record(
        "00000000-0000-0000-0000-000000000012",
        "exports/failing.zip",
        datetime.now(UTC) - timedelta(seconds=1),
    )
    repository = _RepositoryStub([expired])
    unit = _UnitOfWorkStub(repository)

    class _FailingStorage(FakeMediaStorage):
        async def delete(self, key: MediaObjectKey) -> None:
            del key
            raise RuntimeError("storage unavailable")

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=_FailingStorage(),
    )
    result = await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest())

    assert result.candidate_count == 1
    assert result.deleted_count == 0
    assert result.error_count == 1
    assert repository.deleted_job_ids == []


@pytest.mark.asyncio
async def test_expired_cleanup_propagates_storage_cancellation() -> None:
    expired = _record(
        "00000000-0000-0000-0000-000000000019",
        "exports/cancelled-cleanup.zip",
        datetime.now(UTC) - timedelta(seconds=1),
    )
    repository = _RepositoryStub([expired])
    unit = _UnitOfWorkStub(repository)

    class _CancelledStorage(FakeMediaStorage):
        async def delete(self, key: MediaObjectKey) -> None:
            del key
            raise asyncio.CancelledError

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=_CancelledStorage(),
    )

    with pytest.raises(asyncio.CancelledError):
        await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest())
    assert repository.deleted_job_ids == []


@pytest.mark.asyncio
async def test_expired_job_without_storage_key_can_still_be_deleted() -> None:
    expired = _record(
        "00000000-0000-0000-0000-000000000013",
        None,
        datetime.now(UTC) - timedelta(seconds=1),
    )
    repository = _RepositoryStub([expired])
    unit = _UnitOfWorkStub(repository)
    storage = FakeMediaStorage()

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=storage,
    )
    result = await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest())

    assert result.candidate_count == 1
    assert result.deleted_count == 1
    assert result.error_count == 0
    assert repository.deleted_job_ids == [expired.id]
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_database_delete_race_is_counted_as_cleanup_error() -> None:
    expired = _record(
        "00000000-0000-0000-0000-000000000014",
        "exports/already-removed.zip",
        datetime.now(UTC) - timedelta(seconds=1),
    )
    repository = _RepositoryStub([expired], delete_result=False)
    unit = _UnitOfWorkStub(repository)
    storage = FakeMediaStorage()

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=storage,
    )
    result = await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest())

    assert result.candidate_count == 1
    assert result.deleted_count == 0
    assert result.error_count == 1
    assert repository.deleted_job_ids == [expired.id]


@pytest.mark.asyncio
async def test_recover_cancel_requested_deletes_artifact_before_finalizing_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job = _record(
        "00000000-0000-0000-0000-000000000015",
        None,
        datetime.now(UTC) + timedelta(hours=1),
    ).model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED})
    repository = _RepositoryStub([])
    recovery = _CancellationRecoveryStub([job])
    unit = _CancellationRecoveryUnitOfWorkStub(repository, recovery)
    storage = FakeMediaStorage()
    archive_key = f"exports/{job.id}.zip"
    storage.objects[archive_key] = b"cancelled archive"
    events: list[str] = []
    delete_archive = storage.delete
    finalize_job = recovery.finalize_cancelled_job

    async def record_storage_delete(key: MediaObjectKey) -> None:
        events.append("storage_delete")
        await delete_archive(key)

    async def record_finalize(job_id: ExportJobId) -> bool:
        events.append("finalize")
        return await finalize_job(job_id)

    monkeypatch.setattr(storage, "delete", record_storage_delete)
    monkeypatch.setattr(recovery, "finalize_cancelled_job", record_finalize)

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=storage,
    )
    result = await usecase.recover_cancel_requested(batch_size=10)

    assert result == (1, 0)
    assert archive_key not in storage.objects
    assert recovery.finalized_job_ids == [job.id]
    assert events == ["storage_delete", "finalize"]


@pytest.mark.asyncio
async def test_recovery_storage_failure_leaves_cancel_requested_job_pending() -> None:
    job = _record(
        "00000000-0000-0000-0000-000000000016",
        None,
        datetime.now(UTC) + timedelta(hours=1),
    ).model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED})
    repository = _RepositoryStub([])
    recovery = _CancellationRecoveryStub([job])
    unit = _CancellationRecoveryUnitOfWorkStub(repository, recovery)

    class _FailingStorage(FakeMediaStorage):
        async def delete(self, key: MediaObjectKey) -> None:
            del key
            raise RuntimeError("storage unavailable")

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=_FailingStorage(),
    )

    assert await usecase.recover_cancel_requested(batch_size=10) == (0, 1)
    assert recovery.finalized_job_ids == []


@pytest.mark.asyncio
async def test_recovery_reports_job_that_could_not_be_finalized() -> None:
    job = _record(
        "00000000-0000-0000-0000-000000000017",
        None,
        datetime.now(UTC) + timedelta(hours=1),
    ).model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED})
    repository = _RepositoryStub([])
    recovery = _CancellationRecoveryStub([job], finalize_result=False)
    unit = _CancellationRecoveryUnitOfWorkStub(repository, recovery)
    storage = FakeMediaStorage()

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=storage,
    )

    assert await usecase.recover_cancel_requested(batch_size=10) == (0, 1)
    assert recovery.finalized_job_ids == [job.id]


@pytest.mark.asyncio
async def test_recovery_propagates_cancellation_during_storage_cleanup() -> None:
    job = _record(
        "00000000-0000-0000-0000-000000000018",
        None,
        datetime.now(UTC) + timedelta(hours=1),
    ).model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED})
    repository = _RepositoryStub([])
    recovery = _CancellationRecoveryStub([job])
    unit = _CancellationRecoveryUnitOfWorkStub(repository, recovery)

    class _CancelledStorage(FakeMediaStorage):
        async def delete(self, key: MediaObjectKey) -> None:
            del key
            raise asyncio.CancelledError

    usecase = CleanupExpiredExportArchivesUseCase(
        uow_factory=lambda: unit,  # pyright: ignore[reportArgumentType] - focused cleanup double
        storage=_CancelledStorage(),
    )

    with pytest.raises(asyncio.CancelledError):
        await usecase.recover_cancel_requested(batch_size=10)
    assert recovery.finalized_job_ids == []
