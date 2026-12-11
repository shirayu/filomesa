"""Whole-account export runner size and shutdown behavior."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import BinaryIO

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import (
    AudioProperties,
    BlobAttributes,
    ImageProperties,
    MediaStorageInterface,
)
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import ByteSize, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.presentation.export_job_runner import ExportJobRunner
from filomesa.usecase.export.export_chat_with_media import ExportChatWithMediaUseCaseRequest
from tests.fakes.media_storage import MediaStorageTestDouble
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _StorageStub(MediaStorageTestDouble):
    def __init__(self) -> None:
        self.put_calls: list[tuple[MediaObjectKey, bytes, str]] = []

    async def put(
        self,
        key: MediaObjectKey,
        data: BinaryIO,
        content_type: str,
        *,
        attributes: BlobAttributes,
        image_properties: ImageProperties | None = None,
        audio_properties: AudioProperties | None = None,
    ) -> None:
        del attributes, image_properties, audio_properties
        self.put_calls.append((key, data.read(), content_type))


def _job(user_id: UserId, *, archive_limit: ByteSize) -> ExportJobRecord:
    return ExportJobRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        status=ExportJobStatus.RUNNING,
        created_at=datetime.now(UTC),
        retention_seconds=86400,
        archive_size_limit_bytes=archive_limit,
    )


@pytest.mark.asyncio
async def test_total_archive_limit_stops_before_adding_the_next_session(monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    storage = _StorageStub()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    first = ChatSession(id=uuid.uuid4(), user_id=user_id)
    second = ChatSession(id=uuid.uuid4(), user_id=user_id)
    job = _job(user_id, archive_limit=64)
    requested_sessions: list[uuid.UUID] = []
    finished: list[tuple[ExportJobOutcomeCode | None, str]] = []
    written_sessions: list[uuid.UUID] = []

    async def get_owned(job_id: uuid.UUID, requested_user_id: UserId) -> ExportJobRecord:
        assert job_id == job.id
        assert requested_user_id == user_id
        return job

    async def list_sessions(requested_user_id: UserId, *, offset: int, limit: int) -> list[ChatSession]:
        assert requested_user_id == user_id
        assert offset == 0
        assert limit == 100
        return [first, second]

    async def write_session(*, session_id: uuid.UUID, **kwargs: object) -> list[tuple[str, bytes]]:
        del kwargs
        written_sessions.append(session_id)
        return [("session/large.json", b"x" * 256)]

    async def finish(
        job_id: uuid.UUID,
        *,
        error: ExportJobOutcomeCode | None,
        storage_key: MediaObjectKey,
    ) -> bool:
        assert job_id == job.id
        finished.append((error, storage_key))
        return True

    monkeypatch.setattr(runner._state, "get_owned", get_owned)
    monkeypatch.setattr(runner._state, "list_sessions", list_sessions)
    monkeypatch.setattr(runner._state, "is_cancel_requested", _not_cancelled)

    async def heartbeat_ok(job_id: uuid.UUID) -> bool:
        del job_id
        return True

    monkeypatch.setattr(runner._state, "heartbeat", heartbeat_ok)
    monkeypatch.setattr(runner._state, "finish", finish)

    def create_export_usecase(storage_service: MediaStorageInterface, uow: UnitOfWorkInterface) -> _UseCase:
        del storage_service, uow
        return _UseCase(requested_sessions)

    monkeypatch.setattr("filomesa.presentation.export_job_runner.ExportChatWithMediaUseCase", create_export_usecase)
    monkeypatch.setattr("filomesa.presentation.export_job_runner.write_whole_account_session", write_session)

    await runner._build_and_store(job_id=job.id, user_id=user_id)

    assert requested_sessions == [first.id]
    assert written_sessions == [first.id]
    assert finished == [(ExportJobOutcomeCode.TOTAL_SIZE_LIMIT_REACHED, f"exports/{job.id}.zip")]
    assert len(storage.put_calls) == 1
    assert storage.put_calls[0][2] == "application/zip"
    assert storage.put_calls[0][1].startswith(b"PK")


@pytest.mark.asyncio
async def test_heartbeat_loss_interrupts_export_before_storage_write(monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    storage = _StorageStub()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    runner._heartbeat_interval_seconds = 0
    job_id = uuid.uuid4()
    build_started = asyncio.Event()
    build_finished = asyncio.Event()
    failures: list[ExportJobOutcomeCode] = []

    async def claim(requested_job_id: uuid.UUID) -> bool:
        assert requested_job_id == job_id
        return True

    async def heartbeat(requested_job_id: uuid.UUID) -> bool:
        assert requested_job_id == job_id
        return False

    async def fail(requested_job_id: uuid.UUID, error: ExportJobOutcomeCode) -> bool:
        del requested_job_id
        failures.append(error)
        return True

    async def build(*, job_id: uuid.UUID, user_id: UserId) -> None:
        del job_id, user_id
        build_started.set()
        await build_finished.wait()

    monkeypatch.setattr(runner._state, "claim", claim)
    monkeypatch.setattr(runner._state, "heartbeat", heartbeat)
    monkeypatch.setattr(runner._state, "fail", fail)
    monkeypatch.setattr(runner, "_build_and_store", build)

    await asyncio.wait_for(runner._run(job_id=job_id, user_id=user_id), timeout=1)

    assert build_started.is_set()
    assert failures == []
    assert storage.put_calls == []


@pytest.mark.asyncio
async def test_cancellation_marks_running_job_as_shutdown_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    failures: list[tuple[uuid.UUID, ExportJobOutcomeCode]] = []

    async def claim(requested_job_id: uuid.UUID) -> bool:
        assert requested_job_id == job_id
        return True

    async def fail(requested_job_id: uuid.UUID, error: ExportJobOutcomeCode) -> bool:
        failures.append((requested_job_id, error))
        return True

    waiting = asyncio.Event()

    async def wait_for_shutdown(*, job_id: uuid.UUID, user_id: UserId) -> None:
        del job_id, user_id
        await waiting.wait()

    monkeypatch.setattr(runner._state, "claim", claim)
    monkeypatch.setattr(runner._state, "fail", fail)
    monkeypatch.setattr(runner, "_build_and_store", wait_for_shutdown)
    task = asyncio.create_task(runner._run(job_id=job_id, user_id=uuid.uuid4()))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert failures == [(job_id, ExportJobOutcomeCode.SHUTDOWN_INTERRUPTED)]


@pytest.mark.asyncio
async def test_processing_error_marks_claimed_job_as_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    failures: list[tuple[uuid.UUID, ExportJobOutcomeCode]] = []

    async def claim(requested_job_id: uuid.UUID) -> bool:
        assert requested_job_id == job_id
        return True

    async def fail(requested_job_id: uuid.UUID, error: ExportJobOutcomeCode) -> bool:
        failures.append((requested_job_id, error))
        return True

    async def fail_export(*, job_id: uuid.UUID, user_id: UserId) -> None:
        del job_id, user_id
        raise RuntimeError("export failed")

    monkeypatch.setattr(runner._state, "claim", claim)
    monkeypatch.setattr(runner._state, "fail", fail)
    monkeypatch.setattr(runner, "_build_and_store", fail_export)

    await runner._run(job_id=job_id, user_id=uuid.uuid4())

    assert failures == [(job_id, ExportJobOutcomeCode.PROCESSING_FAILED)]


@pytest.mark.asyncio
async def test_cancel_cleanup_deletes_archive_before_finalizing_job(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = _StorageStub()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    deleted: list[MediaObjectKey] = []
    finalized: list[uuid.UUID] = []
    events: list[str] = []

    async def is_cancel_requested(requested_job_id: uuid.UUID, requested_user_id: uuid.UUID) -> bool:
        assert (requested_job_id, requested_user_id) == (job_id, user_id)
        return True

    async def delete(key: MediaObjectKey) -> None:
        deleted.append(key)
        events.append("delete")

    async def finalize(requested_job_id: uuid.UUID) -> bool:
        finalized.append(requested_job_id)
        events.append("finalize")
        return True

    monkeypatch.setattr(runner._state, "is_cancel_requested", is_cancel_requested)
    monkeypatch.setattr(storage, "delete", delete)
    monkeypatch.setattr(runner._state, "finalize_cancelled", finalize)

    await runner._cancel_if_requested(job_id=job_id, user_id=user_id)

    assert deleted == [f"exports/{job_id}.zip"]
    assert finalized == [job_id]
    assert events == ["delete", "finalize"]


@pytest.mark.asyncio
async def test_cancel_cleanup_leaves_job_for_recovery_when_archive_delete_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = _StorageStub()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    finalized: list[uuid.UUID] = []

    async def is_cancel_requested(requested_job_id: uuid.UUID, requested_user_id: uuid.UUID) -> bool:
        assert (requested_job_id, requested_user_id) == (job_id, user_id)
        return True

    async def delete(key: MediaObjectKey) -> None:
        del key
        raise RuntimeError("storage unavailable")

    async def finalize(requested_job_id: uuid.UUID) -> bool:
        finalized.append(requested_job_id)
        return True

    monkeypatch.setattr(runner._state, "is_cancel_requested", is_cancel_requested)
    monkeypatch.setattr(storage, "delete", delete)
    monkeypatch.setattr(runner._state, "finalize_cancelled", finalize)

    await runner._cancel_if_requested(job_id=job_id, user_id=user_id)

    assert finalized == []


@pytest.mark.asyncio
async def test_cancel_cleanup_does_nothing_when_cancel_was_not_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = _StorageStub()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    checks: list[tuple[uuid.UUID, uuid.UUID]] = []

    async def is_cancel_requested(requested_job_id: uuid.UUID, requested_user_id: uuid.UUID) -> bool:
        checks.append((requested_job_id, requested_user_id))
        return False

    monkeypatch.setattr(runner._state, "is_cancel_requested", is_cancel_requested)

    await runner._cancel_if_requested(job_id=job_id, user_id=user_id)

    assert checks == [(job_id, user_id)]
    assert storage.put_calls == []


@pytest.mark.asyncio
async def test_collect_entries_stops_when_a_session_observes_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    session = ChatSession(id=uuid.uuid4(), user_id=user_id)
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    append_calls: list[uuid.UUID] = []

    async def list_sessions(requested_user_id: UserId, *, offset: int, limit: int) -> list[ChatSession]:
        del requested_user_id, offset, limit
        return [session]

    async def append_session(*, session_id: uuid.UUID, **kwargs: object) -> tuple[bool, bool, int]:
        del kwargs
        append_calls.append(session_id)
        return True, False, 22

    monkeypatch.setattr(runner._state, "list_sessions", list_sessions)
    monkeypatch.setattr(runner, "_append_session", append_session)

    entries, limit_reached, cancelled = await runner._collect_entries(
        job_id=uuid.uuid4(), user_id=user_id, archive_size_limit_bytes=1024
    )

    assert entries == []
    assert not limit_reached
    assert cancelled
    assert append_calls == [session.id]


@pytest.mark.asyncio
async def test_build_and_store_stops_if_job_is_missing_or_cancel_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    job = _job(user_id, archive_limit=1024).model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED})
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    owned_jobs: list[ExportJobRecord | None] = [None, job]
    cancellation_checks: list[uuid.UUID] = []
    collection_calls: list[uuid.UUID] = []

    async def get_owned(requested_job_id: uuid.UUID, requested_user_id: uuid.UUID) -> ExportJobRecord | None:
        del requested_job_id
        assert requested_user_id == user_id
        return owned_jobs.pop(0)

    async def cancel_if_requested(*, job_id: uuid.UUID, user_id: uuid.UUID) -> None:
        del user_id
        cancellation_checks.append(job_id)

    async def collect_entries(
        *, job_id: uuid.UUID, user_id: UserId, archive_size_limit_bytes: int
    ) -> tuple[list[tuple[str, bytes]], bool, bool]:
        del user_id, archive_size_limit_bytes
        collection_calls.append(job_id)
        return [], False, False

    monkeypatch.setattr(runner._state, "get_owned", get_owned)
    monkeypatch.setattr(runner, "_cancel_if_requested", cancel_if_requested)
    monkeypatch.setattr(runner, "_collect_entries", collect_entries)

    await runner._build_and_store(job_id=uuid.uuid4(), user_id=user_id)
    assert collection_calls == []

    requested_job_id = uuid.uuid4()
    await runner._build_and_store(job_id=requested_job_id, user_id=user_id)

    assert cancellation_checks == [requested_job_id]
    assert collection_calls == []


async def _not_cancelled(*_args: object) -> bool:
    return False


class _UseCase:
    def __init__(self, requests: list[uuid.UUID]) -> None:
        self._requests = requests

    async def execute(self, request: ExportChatWithMediaUseCaseRequest) -> object:
        self._requests.append(request.session_id)
        return object()
