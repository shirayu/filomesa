"""Unit of Work accessors for durable export job repositories."""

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
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class ExportJobRepositoryAccessMixin:
    @property
    def _repos(self) -> ActiveRepositories: ...  # pragma: no cover

    @property
    def export_job_creator(self) -> ExportJobCreatorRepositoryInterface:
        return self._repos.export_job_creator

    @property
    def export_job_query(self) -> ExportJobQueryRepositoryInterface:
        return self._repos.export_job_query

    @property
    def export_job_lifecycle(self) -> ExportJobLifecycleRepositoryInterface:
        return self._repos.export_job_lifecycle

    @property
    def export_job_recovery(self) -> ExportJobRecoveryRepositoryInterface:
        return self._repos.export_job_recovery

    @property
    def export_job_list(self) -> ExportJobListRepositoryInterface:
        return self._repos.export_job_list

    @property
    def export_job_cancellation(self) -> ExportJobCancellationRepositoryInterface:
        return self._repos.export_job_cancellation

    @property
    def export_job_deletion(self) -> ExportJobDeletionRepositoryInterface:
        return self._repos.export_job_deletion

    @property
    def export_job_cancellation_recovery(self) -> ExportJobCancellationRecoveryRepositoryInterface:
        return self._repos.export_job_cancellation_recovery
