"""Cancellation and recovery boundaries for whole-account export jobs."""

from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.presentation.export_job_runner import ExportJobRunner
from tests.settings_factory import make_test_settings
from tests.unit.presentation.test_export_job_runner import _job, _StorageStub, _UseCase
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stop_point", "cancel_checks", "heartbeat_result", "finish_result", "collected_cancelled", "expected_puts"),
    [
        ("collection_cancel", [], True, True, True, 0),
        ("before_heartbeat", [True], True, True, False, 0),
        ("heartbeat_lost", [False], False, True, False, 0),
        ("after_storage", [False, True], True, True, False, 1),
        ("finish_lost", [False], True, False, False, 1),
    ],
)
async def test_build_and_store_stops_at_cancellation_and_heartbeat_boundaries(
    monkeypatch: pytest.MonkeyPatch,
    stop_point: str,
    cancel_checks: list[bool],
    heartbeat_result: bool,
    finish_result: bool,
    collected_cancelled: bool,
    expected_puts: int,
) -> None:
    user_id = uuid.uuid4()
    job = _job(user_id, archive_limit=1024)
    storage = _StorageStub()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    requested_job_id = job.id
    cancel_requests: list[uuid.UUID] = []

    async def get_owned(job_id: uuid.UUID, requested_user_id: UserId) -> ExportJobRecord:
        assert (job_id, requested_user_id) == (requested_job_id, user_id)
        return job

    async def collect_entries(**_kwargs: object) -> tuple[list[tuple[str, bytes]], bool, bool]:
        return [("sessions/export.json", b"{}")], False, collected_cancelled

    checks = iter(cancel_checks)

    async def is_cancel_requested(_job_id: uuid.UUID, _user_id: UserId) -> bool:
        return next(checks, False)

    async def heartbeat(_job_id: uuid.UUID) -> bool:
        return heartbeat_result

    async def finish(_job_id: uuid.UUID, **_kwargs: object) -> bool:
        return finish_result

    async def cancel_if_requested(*, job_id: uuid.UUID, user_id: UserId) -> None:
        cancel_requests.append(job_id)

    monkeypatch.setattr(runner._state, "get_owned", get_owned)
    monkeypatch.setattr(runner, "_collect_entries", collect_entries)
    monkeypatch.setattr(runner._state, "is_cancel_requested", is_cancel_requested)
    monkeypatch.setattr(runner._state, "heartbeat", heartbeat)
    monkeypatch.setattr(runner._state, "finish", finish)
    monkeypatch.setattr(runner, "_cancel_if_requested", cancel_if_requested)

    if stop_point == "heartbeat_lost":
        from filomesa.presentation.export_job_runner import _ExportJobHeartbeatLostError

        with pytest.raises(_ExportJobHeartbeatLostError):
            await runner._build_and_store(job_id=requested_job_id, user_id=user_id)
    else:
        await runner._build_and_store(job_id=requested_job_id, user_id=user_id)

    assert len(storage.put_calls) == expected_puts
    assert cancel_requests == ([] if stop_point in {"collection_cancel", "heartbeat_lost"} else [job.id])


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_checks", [[True], [False, True], [False, False]])
async def test_append_session_observes_cancellation_and_adds_only_accepted_entries(
    monkeypatch: pytest.MonkeyPatch,
    cancel_checks: list[bool],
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
    entries: list[tuple[str, bytes]] = []
    checks = cancel_checks.copy()
    cancel_requests: list[uuid.UUID] = []

    async def is_cancel_requested(_job_id: uuid.UUID, _user_id: UserId) -> bool:
        return checks.pop(0)

    async def cancel_if_requested(*, job_id: uuid.UUID, user_id: UserId) -> None:
        cancel_requests.append(job_id)

    async def write_session(*, session_id: uuid.UUID, **_kwargs: object) -> list[tuple[str, bytes]]:
        return [(f"sessions/{session_id}.json", b"{}")]

    def create_export_usecase(_storage: MediaStorageInterface, _uow: UnitOfWorkInterface) -> _UseCase:
        return _UseCase([])

    monkeypatch.setattr(runner._state, "is_cancel_requested", is_cancel_requested)
    monkeypatch.setattr(runner, "_cancel_if_requested", cancel_if_requested)
    monkeypatch.setattr("filomesa.presentation.export_job_runner.ExportChatWithMediaUseCase", create_export_usecase)
    monkeypatch.setattr("filomesa.presentation.export_job_runner.write_whole_account_session", write_session)

    cancelled, limit_reached, _archive_size = await runner._append_session(
        entries=entries,
        session_id=session.id,
        job_id=uuid.uuid4(),
        user_id=user_id,
        archive_size_limit_bytes=1024,
        current_archive_size=22,
    )

    cancellation_requested = any(cancel_checks)
    assert cancelled is cancellation_requested
    assert not limit_reached
    assert len(entries) == (0 if cancellation_requested else 1)
    assert len(cancel_requests) == (1 if cancellation_requested else 0)


@pytest.mark.asyncio
async def test_heartbeat_loss_is_owned_by_recovery_without_a_second_failure_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from filomesa.presentation.export_job_runner import _ExportJobHeartbeatLostError

    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    fail = AsyncMock()

    async def claim(_job_id: uuid.UUID) -> bool:
        return True

    async def build(*, job_id: uuid.UUID, user_id: UserId) -> None:
        del job_id, user_id
        raise _ExportJobHeartbeatLostError

    monkeypatch.setattr(runner._state, "claim", claim)
    monkeypatch.setattr(runner._state, "fail", fail)
    monkeypatch.setattr(runner, "_build_and_store", build)

    await runner._run(job_id=job_id, user_id=user_id)

    fail.assert_not_awaited()


@pytest.mark.asyncio
async def test_heartbeat_continues_after_successful_update(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    heartbeat = AsyncMock(return_value=True)
    sleep = AsyncMock(side_effect=[None, asyncio.CancelledError()])
    monkeypatch.setattr(runner._state, "heartbeat", heartbeat)
    monkeypatch.setattr("filomesa.presentation.export_job_runner.asyncio.sleep", sleep)

    with pytest.raises(asyncio.CancelledError):
        await runner._heartbeat(job_id)

    heartbeat.assert_awaited_once_with(job_id)


@pytest.mark.asyncio
async def test_cancel_cleanup_propagates_task_cancellation_from_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    delete = AsyncMock(side_effect=asyncio.CancelledError)
    storage = runner._storage
    monkeypatch.setattr(runner._state, "is_cancel_requested", AsyncMock(return_value=True))
    monkeypatch.setattr(storage, "delete", delete)
    finalize = AsyncMock()
    monkeypatch.setattr(runner._state, "finalize_cancelled", finalize)

    with pytest.raises(asyncio.CancelledError):
        await runner._cancel_if_requested(job_id=job_id, user_id=user_id)

    delete.assert_awaited_once()
    finalize.assert_not_awaited()


@pytest.mark.asyncio
async def test_failure_persistence_error_is_logged_and_suppressed(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=_StorageStub(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    monkeypatch.setattr(runner._state, "fail", AsyncMock(side_effect=RuntimeError("database unavailable")))

    with caplog.at_level("ERROR", logger="filomesa.presentation.export_job_runner"):
        await runner._mark_failed(uuid.uuid4(), ExportJobOutcomeCode.PROCESSING_FAILED)

    assert "Could not persist export job terminal failure" in caplog.text
