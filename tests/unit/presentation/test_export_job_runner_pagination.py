"""Whole-account export session pagination boundary."""

import uuid

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.presentation.export_job_runner import ExportJobRunner
from tests.fakes.media_storage import FakeMediaStorage
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _runner() -> ExportJobRunner:
    return ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=FakeMediaStorage(),
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )


@pytest.mark.asyncio
async def test_collect_entries_advances_full_session_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    runner = _runner()
    first_page = [ChatSession(id=uuid.uuid4(), user_id=user_id) for _ in range(100)]
    final_session = ChatSession(id=uuid.uuid4(), user_id=user_id)
    page_requests: list[tuple[int, int]] = []
    appended: list[uuid.UUID] = []

    async def list_sessions(requested_user_id: UserId, *, offset: int, limit: int) -> list[ChatSession]:
        assert requested_user_id == user_id
        page_requests.append((offset, limit))
        return first_page if offset == 0 else [final_session]

    async def append_session(
        *,
        entries: list[tuple[str, bytes]],
        session_id: uuid.UUID,
        current_archive_size: int,
        **kwargs: object,
    ) -> tuple[bool, bool, int]:
        del kwargs
        appended.append(session_id)
        entries.append((f"session/{session_id}.json", b"{}"))
        return False, False, current_archive_size + 1

    monkeypatch.setattr(runner._state, "list_sessions", list_sessions)
    monkeypatch.setattr(runner, "_append_session", append_session)

    entries, limit_reached, cancelled = await runner._collect_entries(
        job_id=uuid.uuid4(), user_id=user_id, archive_size_limit_bytes=1024
    )

    assert page_requests == [(0, 100), (100, 100)]
    assert appended == [session.id for session in [*first_page, final_session]]
    assert len(entries) == 101
    assert not limit_reached
    assert not cancelled


def test_submit_export_rejects_work_after_shutdown_starts() -> None:
    runner = _runner()
    runner._stopping = True

    with pytest.raises(AppException):
        runner.submit_export(job_id=uuid.uuid4(), user_id=uuid.uuid4())


@pytest.mark.asyncio
async def test_unclaimed_job_only_runs_cancellation_recovery_when_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner()
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    cancellation_checks: list[tuple[uuid.UUID, uuid.UUID]] = []

    async def claim(requested_job_id: uuid.UUID) -> bool:
        assert requested_job_id == job_id
        return False

    async def cancel_if_requested(*, job_id: uuid.UUID, user_id: uuid.UUID) -> None:
        cancellation_checks.append((job_id, user_id))

    monkeypatch.setattr(runner._state, "claim", claim)
    monkeypatch.setattr(runner, "_cancel_if_requested", cancel_if_requested)

    await runner._run(job_id=job_id, user_id=user_id)

    assert cancellation_checks == [(job_id, user_id)]
