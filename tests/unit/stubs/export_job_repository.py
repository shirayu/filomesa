"""Unconfigured export-job repository double for Unit of Work stubs."""

from filomesa.domain.repositories.export_job_repository import (
    ExportJobCancellationRecoveryRepositoryInterface,
    ExportJobCancellationRepositoryInterface,
    ExportJobCreatorRepositoryInterface,
    ExportJobDeletionRepositoryInterface,
    ExportJobLifecycleRepositoryInterface,
    ExportJobListRepositoryInterface,
    ExportJobQueryRepositoryInterface,
    ExportJobRecoveryRepositoryInterface,
)
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, NewExportJob
from filomesa.domain.value_objects.identifiers import DurationSeconds, ExportJobId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class StubExportJobRepository(
    ExportJobCreatorRepositoryInterface,
    ExportJobQueryRepositoryInterface,
    ExportJobLifecycleRepositoryInterface,
    ExportJobRecoveryRepositoryInterface,
    ExportJobListRepositoryInterface,
    ExportJobCancellationRepositoryInterface,
    ExportJobDeletionRepositoryInterface,
    ExportJobCancellationRecoveryRepositoryInterface,
):
    async def create_job(self, job: NewExportJob) -> ExportJobRecord:
        del job
        raise NotImplementedError

    async def fail_pending_job(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool:
        del job_id, error
        raise NotImplementedError

    async def get_job(self, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None:
        del job_id, user_id
        raise NotImplementedError

    async def list_jobs(self, user_id: UserId, *, offset: int, limit: int) -> list[ExportJobRecord]:
        del user_id, offset, limit
        raise NotImplementedError

    async def count_jobs(self, user_id: UserId) -> int:
        del user_id
        raise NotImplementedError

    async def list_expired_jobs(self, limit: int) -> list[ExportJobRecord]:
        del limit
        raise NotImplementedError

    async def list_cancel_requested_jobs(self, limit: int) -> list[ExportJobRecord]:
        del limit
        raise NotImplementedError

    async def reconcile_job(self, job_id: ExportJobId, stale_after_seconds: DurationSeconds) -> bool:
        del job_id, stale_after_seconds
        raise NotImplementedError

    async def claim_job(self, job_id: ExportJobId) -> bool:
        del job_id
        raise NotImplementedError

    async def heartbeat_job(self, job_id: ExportJobId) -> bool:
        del job_id
        raise NotImplementedError

    async def request_cancel(self, job_id: ExportJobId, user_id: UserId) -> bool:
        del job_id, user_id
        raise NotImplementedError

    async def finalize_cancelled_job(self, job_id: ExportJobId) -> bool:
        del job_id
        raise NotImplementedError

    async def finish_job(
        self,
        job_id: ExportJobId,
        *,
        error: ExportJobOutcomeCode | None,
        storage_key: MediaObjectKey,
    ) -> bool:
        del job_id, error, storage_key
        raise NotImplementedError

    async def fail_running_job(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool:
        del job_id, error
        raise NotImplementedError

    async def delete_expired_job(self, job_id: ExportJobId) -> bool:
        del job_id
        raise NotImplementedError

    async def delete_terminal_job(self, job_id: ExportJobId, user_id: UserId) -> bool:
        del job_id, user_id
        raise NotImplementedError

    async def reconcile_stale_jobs(self, stale_after_seconds: DurationSeconds) -> int:
        del stale_after_seconds
        raise NotImplementedError
