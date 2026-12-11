"""Export-job Unit of Work capabilities for the shared test stub."""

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


class ExportJobUnitOfWorkStubMixin:
    _export_job_creator: ExportJobCreatorRepositoryInterface
    _export_job_query: ExportJobQueryRepositoryInterface
    _export_job_lifecycle: ExportJobLifecycleRepositoryInterface
    _export_job_recovery: ExportJobRecoveryRepositoryInterface
    _export_job_list: ExportJobListRepositoryInterface
    _export_job_cancellation: ExportJobCancellationRepositoryInterface
    _export_job_deletion: ExportJobDeletionRepositoryInterface
    _export_job_cancellation_recovery: ExportJobCancellationRecoveryRepositoryInterface

    @property
    def export_job_creator(self) -> ExportJobCreatorRepositoryInterface:
        return self._export_job_creator

    @property
    def export_job_query(self) -> ExportJobQueryRepositoryInterface:
        return self._export_job_query

    @property
    def export_job_lifecycle(self) -> ExportJobLifecycleRepositoryInterface:
        return self._export_job_lifecycle

    @property
    def export_job_recovery(self) -> ExportJobRecoveryRepositoryInterface:
        return self._export_job_recovery

    @property
    def export_job_list(self) -> ExportJobListRepositoryInterface:
        return self._export_job_list

    @property
    def export_job_cancellation(self) -> ExportJobCancellationRepositoryInterface:
        return self._export_job_cancellation

    @property
    def export_job_deletion(self) -> ExportJobDeletionRepositoryInterface:
        return self._export_job_deletion

    @property
    def export_job_cancellation_recovery(self) -> ExportJobCancellationRecoveryRepositoryInterface:
        return self._export_job_cancellation_recovery
