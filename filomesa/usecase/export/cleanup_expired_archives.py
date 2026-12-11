"""Use case for deleting expired whole-account export archives."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from pydantic import Field

from filomesa.domain.constants import ExportSettingsDefaults
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.export_job import export_job_archive_key
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class CleanupExpiredExportArchivesUseCaseRequest(UseCaseRequest):
    """Limits for one expired export archive cleanup run."""

    batch_size: int = Field(default=ExportSettingsDefaults.EXPORT_ARCHIVE_CLEANUP_BATCH_SIZE, gt=0)


class CleanupExpiredExportArchivesUseCaseResult(UseCaseResponse):
    """Counts produced by one expired export archive cleanup run."""

    candidate_count: int
    deleted_count: int
    error_count: int


class CleanupExpiredExportArchivesUseCase:
    """Delete expired terminal export jobs after deleting their storage objects."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWorkInterface],
        storage: MediaStorageInterface,
    ) -> None:
        self._uow_factory = uow_factory
        self._storage = storage

    async def execute(
        self,
        request: CleanupExpiredExportArchivesUseCaseRequest,
    ) -> CleanupExpiredExportArchivesUseCaseResult:
        async with self._uow_factory() as uow:
            jobs = await uow.export_job_query.list_expired_jobs(request.batch_size)

        deleted_count = 0
        error_count = 0
        for job in jobs:
            try:
                if job.storage_key is not None:
                    await self._storage.delete(job.storage_key)
            except asyncio.CancelledError:
                raise
            except Exception:
                error_count += 1
                continue

            async with self._uow_factory() as uow:
                deleted = await uow.export_job_lifecycle.delete_expired_job(job.id)
                await uow.commit()
            if deleted:
                deleted_count += 1
            else:
                error_count += 1

        return CleanupExpiredExportArchivesUseCaseResult(
            candidate_count=len(jobs),
            deleted_count=deleted_count,
            error_count=error_count,
        )

    async def recover_cancel_requested(self, batch_size: int) -> tuple[int, int]:
        """Delete deterministic cancellation artifacts and settle recoverable rows."""
        async with self._uow_factory() as uow:
            jobs = await uow.export_job_cancellation_recovery.list_cancel_requested_jobs(batch_size)

        finalized_count = 0
        error_count = 0
        for job in jobs:
            try:
                await self._storage.delete(export_job_archive_key(job.id))
            except asyncio.CancelledError:
                raise
            except Exception:
                error_count += 1
                continue

            async with self._uow_factory() as uow:
                finalized = await uow.export_job_cancellation_recovery.finalize_cancelled_job(job.id)
                await uow.commit()
            if finalized:
                finalized_count += 1
            else:
                error_count += 1
        return finalized_count, error_count
