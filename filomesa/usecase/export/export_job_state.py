"""Transaction-owning use cases for durable export job state."""

from collections.abc import Callable

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionSort
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import DurationSeconds, ExportJobId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class ExportJobStateUseCase:
    """Own short transactions for runner lifecycle commands and owner-scoped reads."""

    def __init__(self, uow_factory: Callable[[], UnitOfWorkInterface]) -> None:
        self._uow_factory = uow_factory

    async def claim(self, job_id: ExportJobId) -> bool:
        async with self._uow_factory() as uow:
            claimed = await uow.export_job_lifecycle.claim_job(job_id)
            await uow.commit()
            return claimed

    async def heartbeat(self, job_id: ExportJobId) -> bool:
        async with self._uow_factory() as uow:
            updated = await uow.export_job_lifecycle.heartbeat_job(job_id)
            await uow.commit()
            return updated

    async def is_cancel_requested(self, job_id: ExportJobId, user_id: UserId) -> bool:
        async with self._uow_factory() as uow:
            job = await uow.export_job_query.get_job(job_id, user_id)
            return job is not None and job.status is ExportJobStatus.CANCEL_REQUESTED

    async def finalize_cancelled(self, job_id: ExportJobId) -> bool:
        async with self._uow_factory() as uow:
            finalized = await uow.export_job_lifecycle.finalize_cancelled_job(job_id)
            await uow.commit()
            return finalized

    async def get_owned(self, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None:
        async with self._uow_factory() as uow:
            return await uow.export_job_query.get_job(job_id, user_id)

    async def list_sessions(self, user_id: UserId, *, offset: int, limit: int) -> list[ChatSession]:
        async with self._uow_factory() as uow:
            return await uow.chat_session_list_query.list_user_sessions(
                user_id,
                offset=offset,
                limit=limit,
                sort=ChatSessionSort.CREATED_AT_ASC,
            )

    async def finish(
        self,
        job_id: ExportJobId,
        *,
        error: ExportJobOutcomeCode | None,
        storage_key: MediaObjectKey,
    ) -> bool:
        async with self._uow_factory() as uow:
            updated = await uow.export_job_lifecycle.finish_job(job_id, error=error, storage_key=storage_key)
            await uow.commit()
            return updated

    async def fail(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool:
        async with self._uow_factory() as uow:
            updated = await uow.export_job_lifecycle.fail_running_job(job_id, error)
            await uow.commit()
            return updated

    async def reconcile_stale_jobs(self, stale_after_seconds: DurationSeconds) -> int:
        async with self._uow_factory() as uow:
            updated = await uow.export_job_recovery.reconcile_stale_jobs(stale_after_seconds)
            await uow.commit()
            return updated


class GetExportJobUseCase:
    """Owner-scope job reads, lazy recovery, and expiry filtering."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def get_status(
        self,
        *,
        job_id: ExportJobId,
        user_id: UserId,
        stale_after_seconds: DurationSeconds,
    ) -> ExportJobRecord | None:
        async with self._uow:
            job = await self._uow.export_job_query.get_job(job_id, user_id)
            if job is None:
                return None
            await self._uow.export_job_query.reconcile_job(job_id, stale_after_seconds)
            await self._uow.commit()
            job = await self._uow.export_job_query.get_job(job_id, user_id)
            now = await self._uow.database_clock.get_now()
            return None if job is None or (job.expires_at is not None and job.expires_at <= now) else job

    async def get_download(self, *, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None:
        async with self._uow:
            job = await self._uow.export_job_query.get_job(job_id, user_id)
            now = await self._uow.database_clock.get_now()
            return None if job is None or (job.expires_at is not None and job.expires_at <= now) else job

    async def list_jobs(
        self, *, user_id: UserId, offset: int, limit: int
    ) -> tuple[list[ExportJobRecord], int | None, int]:
        async with self._uow:
            total_count = await self._uow.export_job_list.count_jobs(user_id)
            jobs = await self._uow.export_job_list.list_jobs(user_id, offset=offset, limit=limit + 1)
            page = jobs[:limit]
            next_offset = offset + len(page) if len(jobs) > limit else None
            return page, next_offset, total_count


class CancelExportJobUseCase:
    """Transition an owned active export into cooperative cancellation."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, *, job_id: ExportJobId, user_id: UserId) -> tuple[ExportJobRecord, bool] | None:
        async with self._uow:
            job = await self._uow.export_job_cancellation.get_job(job_id, user_id)
            now = await self._uow.database_clock.get_now()
            if job is None or (job.expires_at is not None and job.expires_at <= now):
                return None
            if job.status in {ExportJobStatus.CANCEL_REQUESTED, ExportJobStatus.CANCELLED}:
                return job, False
            if job.status not in {ExportJobStatus.PENDING, ExportJobStatus.RUNNING}:
                raise AppException(ChatErrorCode.EXPORT_JOB_STATE_CONFLICT, "Export job cannot be cancelled")
            updated = await self._uow.export_job_cancellation.request_cancel(job_id, user_id)
            if not updated:
                current = await self._uow.export_job_cancellation.get_job(job_id, user_id)
                if current is None or (current.expires_at is not None and current.expires_at <= now):
                    return None
                if current.status in {ExportJobStatus.CANCEL_REQUESTED, ExportJobStatus.CANCELLED}:
                    return current, False
                raise AppException(ChatErrorCode.EXPORT_JOB_STATE_CONFLICT, "Export job cannot be cancelled")
            await self._uow.commit()
            return job.model_copy(update={"status": ExportJobStatus.CANCEL_REQUESTED}), True


class DeleteExportJobUseCase:
    """Delete an owned terminal job only after its archive is removed."""

    def __init__(self, uow: UnitOfWorkInterface, storage: MediaStorageInterface) -> None:
        self._uow = uow
        self._storage = storage

    async def execute(self, *, job_id: ExportJobId, user_id: UserId) -> bool | None:
        async with self._uow:
            job = await self._uow.export_job_deletion.get_job(job_id, user_id)
            now = await self._uow.database_clock.get_now()
            if job is None or (job.expires_at is not None and job.expires_at <= now):
                return None
            if not job.status.is_terminal:
                raise AppException(ChatErrorCode.EXPORT_JOB_STATE_CONFLICT, "Export job is still active")
            if job.storage_key is not None:
                await self._delete_storage(job.storage_key)
            elif job.status is ExportJobStatus.CANCELLED:
                from filomesa.domain.value_objects.export_job import export_job_archive_key

                await self._delete_storage(export_job_archive_key(job.id))
            deleted = await self._uow.export_job_deletion.delete_terminal_job(job_id, user_id)
            if deleted:
                await self._uow.commit()
            return deleted

    async def _delete_storage(self, key: MediaObjectKey) -> None:
        try:
            await self._storage.delete(key)
        except AppException:
            raise
        except Exception as error:
            from filomesa.domain.errors.codes import MediaErrorCode

            raise AppException(MediaErrorCode.STORAGE_ERROR, "Export archive could not be deleted") from error
