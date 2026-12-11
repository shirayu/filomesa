"""Background executor for durable whole-account export jobs."""

from __future__ import annotations

import asyncio
import logging
import zipfile
from collections.abc import Callable
from io import BytesIO
from zlib import compressobj

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import BlobAttributes, MediaStorageInterface
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobStatus, export_job_archive_key
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds, ExportJobId, SessionId, UserId
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.maintenance.supervisor import AsyncTaskSupervisor
from filomesa.presentation.export_archive import write_whole_account_session
from filomesa.usecase.export.export_chat_with_media import (
    ExportChatWithMediaUseCase,
    ExportChatWithMediaUseCaseRequest,
)
from filomesa.usecase.export.export_job_state import ExportJobStateUseCase

logger = logging.getLogger(__name__)

ZIP_END_OF_CENTRAL_DIRECTORY_FIXED_LENGTH = 22
ZIP_LOCAL_FILE_HEADER_FIXED_LENGTH = 30
ZIP_CENTRAL_DIRECTORY_HEADER_FIXED_LENGTH = 46
ZIP_FILENAME_COPY_COUNT = 2
EXPORT_SESSION_FETCH_COUNT = 100


class _ExportJobHeartbeatLostError(Exception):
    """Signal that a concurrent recovery operation took ownership of the job."""


class ExportJobRunner(AsyncTaskSupervisor):
    """Supervise durable export execution and settle every interrupted job."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWorkInterface],
        storage: MediaStorageInterface,
        settings: Settings,
        heartbeat_interval_seconds: DurationSeconds,
        shutdown_grace_seconds: DurationSeconds,
    ) -> None:
        super().__init__(shutdown_grace_seconds=shutdown_grace_seconds)
        self._uow_factory = uow_factory
        self._storage = storage
        self._settings = settings
        self._heartbeat_interval_seconds = heartbeat_interval_seconds
        self._state = ExportJobStateUseCase(uow_factory)

    def submit_export(self, *, job_id: ExportJobId, user_id: UserId) -> None:
        if self.is_stopping:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "export job runner is stopping")
        self._create_and_register_task(self._run(job_id=job_id, user_id=user_id), name=f"export-job-{job_id}")

    async def _run(self, *, job_id: ExportJobId, user_id: UserId) -> None:
        try:
            claimed = await self._state.claim(job_id)
            if not claimed:
                await self._cancel_if_requested(job_id=job_id, user_id=user_id)
                return
            heartbeat = self._create_and_register_task(self._heartbeat(job_id), name=f"export-job-heartbeat-{job_id}")
            build = self._create_and_register_task(
                self._build_and_store(job_id=job_id, user_id=user_id),
                name=f"export-job-build-{job_id}",
            )
            try:
                done, _ = await asyncio.wait({heartbeat, build}, return_when=asyncio.FIRST_COMPLETED)
                if heartbeat in done:
                    heartbeat.exception()
                    build.cancel()
                    await asyncio.gather(build, return_exceptions=True)
                else:
                    heartbeat.cancel()
                    await asyncio.gather(heartbeat, return_exceptions=True)
                    build.result()
            finally:
                if not heartbeat.done():
                    heartbeat.cancel()
                if not build.done():
                    build.cancel()
                await asyncio.gather(heartbeat, build, return_exceptions=True)
        except asyncio.CancelledError:
            await self._mark_failed(job_id, ExportJobOutcomeCode.SHUTDOWN_INTERRUPTED)
            raise
        except _ExportJobHeartbeatLostError:
            logger.info("Export job %s was terminalized while it was running", job_id)
        except Exception:
            logger.exception("Whole-account export job failed")
            await self._mark_failed(job_id, ExportJobOutcomeCode.PROCESSING_FAILED)

    async def _heartbeat(self, job_id: ExportJobId) -> None:
        while True:
            await asyncio.sleep(self._heartbeat_interval_seconds)
            updated = await self._state.heartbeat(job_id)
            if not updated:
                raise _ExportJobHeartbeatLostError

    async def _build_and_store(self, *, job_id: ExportJobId, user_id: UserId) -> None:
        job = await self._state.get_owned(job_id, user_id)
        if job is None:
            return
        if job.status is ExportJobStatus.CANCEL_REQUESTED:
            await self._cancel_if_requested(job_id=job_id, user_id=user_id)
            return
        entries, limit_reached, cancelled = await self._collect_entries(
            job_id=job_id,
            user_id=user_id,
            archive_size_limit_bytes=job.archive_size_limit_bytes,
        )
        if cancelled:
            return

        archive_bytes = await asyncio.to_thread(_build_archive, entries)
        storage_key = export_job_archive_key(job_id)
        if await self._state.is_cancel_requested(job_id, user_id):
            await self._cancel_if_requested(job_id=job_id, user_id=user_id)
            return
        if not await self._state.heartbeat(job_id):
            raise _ExportJobHeartbeatLostError
        await self._storage.put(storage_key, BytesIO(archive_bytes), "application/zip", attributes=BlobAttributes())
        if await self._state.is_cancel_requested(job_id, user_id):
            await self._cancel_if_requested(job_id=job_id, user_id=user_id)
            return
        finished = await self._state.finish(
            job_id,
            error=(ExportJobOutcomeCode.TOTAL_SIZE_LIMIT_REACHED if limit_reached else None),
            storage_key=storage_key,
        )
        if not finished:
            await self._cancel_if_requested(job_id=job_id, user_id=user_id)

    async def _collect_entries(
        self,
        *,
        job_id: ExportJobId,
        user_id: UserId,
        archive_size_limit_bytes: ByteSize,
    ) -> tuple[list[tuple[str, bytes]], bool, bool]:
        entries: list[tuple[str, bytes]] = []
        archive_size = ZIP_END_OF_CENTRAL_DIRECTORY_FIXED_LENGTH
        offset = 0
        limit = EXPORT_SESSION_FETCH_COUNT
        while True:
            sessions = await self._state.list_sessions(user_id, offset=offset, limit=limit)
            if not sessions:
                return entries, False, False
            for session in sessions:
                cancelled, limit_reached, archive_size = await self._append_session(
                    entries=entries,
                    session_id=session.id,
                    job_id=job_id,
                    user_id=user_id,
                    archive_size_limit_bytes=archive_size_limit_bytes,
                    current_archive_size=archive_size,
                )
                if cancelled:
                    return entries, False, True
                if limit_reached:
                    return entries, True, False
            if len(sessions) < limit:
                return entries, False, False
            offset += len(sessions)

    async def _append_session(
        self,
        *,
        entries: list[tuple[str, bytes]],
        session_id: SessionId,
        job_id: ExportJobId,
        user_id: UserId,
        archive_size_limit_bytes: ByteSize,
        current_archive_size: int,
    ) -> tuple[bool, bool, int]:
        if await self._state.is_cancel_requested(job_id, user_id):
            await self._cancel_if_requested(job_id=job_id, user_id=user_id)
            return True, False, current_archive_size
        usecase = ExportChatWithMediaUseCase(self._storage, self._uow_factory())
        result = await usecase.execute(
            ExportChatWithMediaUseCaseRequest(
                session_id=session_id,
                user_id=user_id,
                max_media_total_bytes=self._settings.export.zip_max_media_total_bytes,
                offset=0,
                limit=None,
                order="asc",
            )
        )
        added = await write_whole_account_session(
            session_id=session_id,
            format=ChatExportFormat.JSON,
            result=result,
        )
        if await self._state.is_cancel_requested(job_id, user_id):
            await self._cancel_if_requested(job_id=job_id, user_id=user_id)
            return True, False, current_archive_size
        added_archive_size = await asyncio.to_thread(_measure_entries_size, added)
        next_archive_size = current_archive_size + added_archive_size
        if next_archive_size > archive_size_limit_bytes:
            return False, True, current_archive_size
        entries.extend(added)
        return False, False, next_archive_size

    async def _cancel_if_requested(self, *, job_id: ExportJobId, user_id: UserId) -> None:
        if not await self._state.is_cancel_requested(job_id, user_id):
            return
        try:
            await self._storage.delete(export_job_archive_key(job_id))
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Could not clean up cancelled export job archive")
            return
        await self._state.finalize_cancelled(job_id)

    async def _mark_failed(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> None:
        try:
            await self._state.fail(job_id, error)
        except Exception:
            logger.exception("Could not persist export job terminal failure")


def _build_archive(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


def _measure_entries_size(entries: list[tuple[str, bytes]]) -> int:
    """Measure each entry's ZIP contribution without rebuilding prior entries."""
    size = 0
    for name, data in entries:
        filename_size = len(name.encode("utf-8"))
        compressor = compressobj(wbits=-15)
        finish_compression = compressor.flush
        compressed_size = len(compressor.compress(data)) + len(finish_compression())
        size += (
            compressed_size
            + ZIP_LOCAL_FILE_HEADER_FIXED_LENGTH
            + ZIP_CENTRAL_DIRECTORY_HEADER_FIXED_LENGTH
            + ZIP_FILENAME_COPY_COUNT * filename_size
        )
    return size
