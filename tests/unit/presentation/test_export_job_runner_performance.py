"""Performance and cancellation guarantees for archive construction."""

from __future__ import annotations

import asyncio
import threading
import uuid
from datetime import UTC, datetime
from io import BytesIO
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from filomesa.domain.value_objects.export_job import ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.presentation import export_job_runner
from filomesa.presentation.export_job_runner import ExportJobRunner, _build_archive, _measure_entries_size
from tests.fakes.media_storage import FakeMediaStorage
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def test_archive_size_measurement_matches_zipfile_for_fixed_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = [
        ("session_01/chat.json", b'{"title":"portable","messages":[]}'),
        ("session_01/media/image.bin", bytes(range(256)) * 16),
        ("session_02/chat.json", b'{"title":"second","messages":[1,2,3]}'),
    ]

    compressor_factory = Mock(wraps=export_job_runner.compressobj)
    monkeypatch.setattr(export_job_runner, "compressobj", compressor_factory)
    archive_bytes = _build_archive(entries)
    compressor_factory.reset_mock()
    measured_size = _measure_entries_size(entries)

    assert compressor_factory.call_count == len(entries)
    assert len(archive_bytes) == measured_size + 22
    with ZipFile(BytesIO(archive_bytes)) as archive:
        assert archive.namelist() == [name for name, _ in entries]
        assert [(name, archive.read(name)) for name in archive.namelist()] == entries


@pytest.mark.asyncio
async def test_archive_compression_runs_off_loop_and_cannot_store_after_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    job = ExportJobRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        status=ExportJobStatus.RUNNING,
        created_at=datetime.now(UTC),
        retention_seconds=86400,
        archive_size_limit_bytes=4096,
    )
    storage = FakeMediaStorage()
    runner = ExportJobRunner(
        uow_factory=StubUnitOfWork,
        storage=storage,
        settings=make_test_settings(),
        heartbeat_interval_seconds=30,
        shutdown_grace_seconds=1,
    )
    worker_started = threading.Event()
    worker_release = threading.Event()
    worker_finished = threading.Event()
    loop_thread_id = threading.get_ident()

    async def get_owned(job_id: uuid.UUID, requested_user_id: UserId) -> ExportJobRecord:
        assert job_id == job.id
        assert requested_user_id == user_id
        return job

    async def collect_entries(**_kwargs: object) -> tuple[list[tuple[str, bytes]], bool, bool]:
        return [("session/chat.json", b"{}")], False, False

    def build_archive(_entries: list[tuple[str, bytes]]) -> bytes:
        assert threading.get_ident() != loop_thread_id
        worker_started.set()
        assert worker_release.wait(timeout=2)
        worker_finished.set()
        return b"PK archive"

    monkeypatch.setattr(runner._state, "get_owned", get_owned)
    monkeypatch.setattr(runner, "_collect_entries", collect_entries)
    monkeypatch.setattr("filomesa.presentation.export_job_runner._build_archive", build_archive)

    build_task = asyncio.create_task(runner._build_and_store(job_id=job.id, user_id=user_id))
    assert await asyncio.wait_for(asyncio.to_thread(worker_started.wait, 1), timeout=2)
    await asyncio.wait_for(asyncio.sleep(0), timeout=0.1)
    build_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await build_task

    worker_release.set()
    assert await asyncio.wait_for(asyncio.to_thread(worker_finished.wait, 1), timeout=2)
    assert storage.objects == {}
