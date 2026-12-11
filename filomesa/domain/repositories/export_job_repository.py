"""Persistence contract for durable whole-account export jobs."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, NewExportJob
from filomesa.domain.value_objects.identifiers import DurationSeconds, ExportJobId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


@runtime_checkable
class ExportJobCreatorRepositoryInterface(Protocol):
    async def create_job(self, job: NewExportJob) -> ExportJobRecord: ...  # pragma: no cover

    async def fail_pending_job(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool: ...  # pragma: no cover


@runtime_checkable
class ExportJobQueryRepositoryInterface(Protocol):
    async def get_job(self, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None: ...  # pragma: no cover

    async def list_jobs(
        self, user_id: UserId, *, offset: int, limit: int
    ) -> list[ExportJobRecord]: ...  # pragma: no cover

    async def list_expired_jobs(self, limit: int) -> list[ExportJobRecord]: ...  # pragma: no cover

    async def list_cancel_requested_jobs(self, limit: int) -> list[ExportJobRecord]: ...  # pragma: no cover

    async def reconcile_job(
        self, job_id: ExportJobId, stale_after_seconds: DurationSeconds
    ) -> bool: ...  # pragma: no cover


@runtime_checkable
class ExportJobLifecycleRepositoryInterface(Protocol):
    async def claim_job(self, job_id: ExportJobId) -> bool: ...  # pragma: no cover

    async def heartbeat_job(self, job_id: ExportJobId) -> bool: ...  # pragma: no cover

    async def request_cancel(self, job_id: ExportJobId, user_id: UserId) -> bool: ...  # pragma: no cover

    async def finalize_cancelled_job(self, job_id: ExportJobId) -> bool: ...  # pragma: no cover

    async def finish_job(
        self,
        job_id: ExportJobId,
        *,
        error: ExportJobOutcomeCode | None,
        storage_key: MediaObjectKey,
    ) -> bool: ...  # pragma: no cover

    async def fail_running_job(self, job_id: ExportJobId, error: ExportJobOutcomeCode) -> bool: ...  # pragma: no cover

    async def delete_expired_job(self, job_id: ExportJobId) -> bool: ...  # pragma: no cover

    async def delete_terminal_job(self, job_id: ExportJobId, user_id: UserId) -> bool: ...  # pragma: no cover


@runtime_checkable
class ExportJobRecoveryRepositoryInterface(Protocol):
    async def reconcile_stale_jobs(self, stale_after_seconds: DurationSeconds) -> int: ...  # pragma: no cover


# lint: uow-exempt - capability facet is grouped by ExportJobUnitOfWorkInterface on UnitOfWorkInterface
@runtime_checkable
class ExportJobListRepositoryInterface(Protocol):
    async def count_jobs(self, user_id: UserId) -> int: ...  # pragma: no cover

    async def list_jobs(
        self, user_id: UserId, *, offset: int, limit: int
    ) -> list[ExportJobRecord]: ...  # pragma: no cover


# lint: uow-exempt - capability facet is grouped by ExportJobUnitOfWorkInterface on UnitOfWorkInterface
@runtime_checkable
class ExportJobCancellationRepositoryInterface(Protocol):
    async def get_job(self, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None: ...  # pragma: no cover

    async def request_cancel(self, job_id: ExportJobId, user_id: UserId) -> bool: ...  # pragma: no cover


# lint: uow-exempt - capability facet is grouped by ExportJobUnitOfWorkInterface on UnitOfWorkInterface
@runtime_checkable
class ExportJobDeletionRepositoryInterface(Protocol):
    async def get_job(self, job_id: ExportJobId, user_id: UserId) -> ExportJobRecord | None: ...  # pragma: no cover

    async def delete_terminal_job(self, job_id: ExportJobId, user_id: UserId) -> bool: ...  # pragma: no cover


# lint: uow-exempt - capability facet is grouped by ExportJobUnitOfWorkInterface on UnitOfWorkInterface
@runtime_checkable
class ExportJobCancellationRecoveryRepositoryInterface(Protocol):
    async def list_cancel_requested_jobs(self, limit: int) -> list[ExportJobRecord]: ...  # pragma: no cover

    async def finalize_cancelled_job(self, job_id: ExportJobId) -> bool: ...  # pragma: no cover


# lint: uow-exempt - capability grouping is inherited by UnitOfWorkInterface
class ExportJobUnitOfWorkInterface(Protocol):
    @property
    def export_job_list(self) -> ExportJobListRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_cancellation(self) -> ExportJobCancellationRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_deletion(self) -> ExportJobDeletionRepositoryInterface: ...  # pragma: no cover

    @property
    def export_job_cancellation_recovery(
        self,
    ) -> ExportJobCancellationRecoveryRepositoryInterface: ...  # pragma: no cover
