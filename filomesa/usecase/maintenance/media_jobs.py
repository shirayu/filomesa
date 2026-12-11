"""Maintenance job adapters for media integrity scanning and automatic cleanup."""

from __future__ import annotations

import logging
from collections.abc import Callable

from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
    MaintenanceJobSummary,
)
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.usecase.export.cleanup_expired_archives import (
    CleanupExpiredExportArchivesUseCase,
    CleanupExpiredExportArchivesUseCaseRequest,
)
from filomesa.usecase.media.maintenance import (
    CleanupExpiredPendingMediaUseCase,
    CleanupExpiredPendingMediaUseCaseRequest,
    CleanupExpiredTemporaryAssetsUseCase,
    CleanupExpiredTemporaryAssetsUseCaseRequest,
    CleanupOrphanedMediaAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCaseRequest,
    ScanMediaIntegrityUseCase,
    ScanMediaIntegrityUseCaseRequest,
)

logger = logging.getLogger(__name__)


class CleanupExpiredExportArchivesJob:
    """Delete expired export storage objects and their terminal job records."""

    def __init__(
        self,
        *,
        usecase_factory: Callable[[], CleanupExpiredExportArchivesUseCase],
        batch_size: int,
    ) -> None:
        self._usecase_factory = usecase_factory
        self._batch_size = batch_size

    @property
    def name(self) -> str:
        return "cleanup_expired_export_archives"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        del context
        usecase = self._usecase_factory()
        cancelled_count, cancellation_error_count = await usecase.recover_cancel_requested(self._batch_size)
        result = await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest(batch_size=self._batch_size))
        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=result.deleted_count + cancelled_count,
            error_count=result.error_count + cancellation_error_count,
            summary=MaintenanceJobSummary(
                deleted_count=result.deleted_count + cancelled_count,
                failed_count=result.error_count + cancellation_error_count,
                scanned_count=result.candidate_count + cancelled_count + cancellation_error_count,
            ),
        )


class CleanupExpiredPendingMediaJob:
    """Delete expired pending media objects across all users."""

    def __init__(
        self,
        *,
        usecase: CleanupExpiredPendingMediaUseCase,
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._usecase = usecase
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        return "cleanup_expired_pending_media"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        execution = self._execution_settings_factory().cleanup_expired_pending_media
        result = await self._usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(
                user_id=None,
                pending_retention_seconds=execution.pending_retention_seconds,
                page_limit=execution.page_limit,
            )
        )
        summary = MaintenanceJobSummary(
            deleted_count=result.deleted_count,
            failed_count=result.error_count,
            expired_pending_count=result.expired_pending_count,
            pages_processed=result.pages_processed,
        )
        if result.expired_pending_count >= execution.expired_pending_warning_threshold:
            logger.warning(
                "Expired pending media cleanup exceeded warning threshold",
                extra={
                    "job_name": self.name,
                    "run_id": context.maintenance_run_token,
                    "expired_pending_count": result.expired_pending_count,
                    "warning_threshold": execution.expired_pending_warning_threshold,
                    "deleted_count": result.deleted_count,
                    "failed_count": result.error_count,
                },
            )
        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=result.deleted_count,
            error_count=result.error_count,
            message=f"Pages processed: {result.pages_processed}" if result.pages_processed > 0 else None,
            summary=summary,
        )


class ScanMediaIntegrityJob:
    """Scan DB vs S3 consistency and log missing/orphaned media."""

    def __init__(
        self,
        *,
        usecase_factory: Callable[[], ScanMediaIntegrityUseCase],
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._usecase_factory = usecase_factory
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        return "scan_media_integrity"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        execution = self._execution_settings_factory().scan_media_integrity
        usecase = self._usecase_factory()
        result = await usecase.execute(
            ScanMediaIntegrityUseCaseRequest(
                user_id=None,
                scan_max_pages=execution.scan_max_pages,
                page_limit=execution.page_limit,
            )
        )
        status = MaintenanceJobStatus.SKIPPED if result.truncated else MaintenanceJobStatus.SUCCESS
        message = result.message
        if message is None and result.scanned_count > 0:
            message = (
                f"Scanned {result.scanned_count} object(s): "
                f"{result.orphaned_storage_count} orphaned, "
                f"{result.missing_storage_count} missing, "
                f"{result.pending_count} pending"
            )
        return MaintenanceJobResult(
            status=status,
            processed_count=result.scanned_count,
            error_count=result.missing_storage_count,
            message=message,
            summary=MaintenanceJobSummary(
                scanned_count=result.scanned_count,
                orphaned_count=result.orphaned_storage_count,
                expired_pending_count=result.pending_count,
                failed_count=result.missing_storage_count,
                pages_processed=result.pages_scanned,
            ),
        )


class CleanupOrphanedMediaJob:
    """Claim and delete PERSISTENT media assets whose sampled policy admits deletion now.

    interval_seconds (the scheduler cadence for this job) is a poll cadence, not a
    deletion completion deadline: candidate/blocked/claimed/retried/deleted/error
    counts and pages_scanned describe one run's progress, not an absolute time bound.
    """

    def __init__(
        self,
        *,
        usecase_factory: Callable[[], CleanupOrphanedMediaAssetsUseCase],
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._usecase_factory = usecase_factory
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        return "cleanup_orphaned_media"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        execution = self._execution_settings_factory().cleanup_orphaned_media
        usecase = self._usecase_factory()
        result = await usecase.execute(
            CleanupOrphanedMediaAssetsUseCaseRequest(
                candidate_page_limit=execution.candidate_page_limit,
                claim_batch_limit=execution.claim_batch_limit,
                claim_retry_seconds=execution.claim_retry_seconds,
            )
        )
        summary = MaintenanceJobSummary(
            deleted_count=result.deleted_count,
            skipped_count=result.blocked_count,
            failed_count=result.error_count,
            orphaned_count=result.claimed_count,
            claimed_count=result.claimed_count,
            pages_processed=result.pages_scanned,
        )
        if result.claimed_count >= execution.orphaned_warning_threshold:
            logger.warning(
                "Orphaned media asset cleanup exceeded warning threshold",
                extra={
                    "job_name": self.name,
                    "run_id": context.maintenance_run_token,
                    "candidate_count": result.candidate_count,
                    "claimed_count": result.claimed_count,
                    "warning_threshold": execution.orphaned_warning_threshold,
                    "deleted_count": result.deleted_count,
                    "retried_count": result.retried_count,
                    "failed_count": result.error_count,
                    "inventory_pass_completed": result.inventory_pass_completed,
                },
            )
        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=result.deleted_count,
            error_count=result.error_count,
            message=(
                f"Pages scanned: {result.pages_scanned}, "
                f"candidates: {result.candidate_count}, "
                f"claimed: {result.claimed_count}, "
                f"retried: {result.retried_count}, "
                f"inventory pass completed: {result.inventory_pass_completed}"
            ),
            summary=summary,
        )


class CleanupExpiredTemporaryAssetsJob:
    """Delete expired temporary media assets using the DB as source of truth."""

    def __init__(
        self,
        *,
        usecase_factory: Callable[[], CleanupExpiredTemporaryAssetsUseCase],
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._usecase_factory = usecase_factory
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        return "cleanup_expired_temporary_assets"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        execution = self._execution_settings_factory().cleanup_expired_temporary_assets
        usecase = self._usecase_factory()
        result = await usecase.execute(CleanupExpiredTemporaryAssetsUseCaseRequest(batch_size=execution.batch_size))
        message: str | None = None
        if result.claimed_count > 0:
            message = (
                f"Claimed: {result.claimed_count}, "
                f"Deleted from DB: {result.deleted_count}, "
                f"Storage errors: {result.error_count}"
            )
        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=result.deleted_count,
            error_count=result.error_count,
            message=message,
            summary=MaintenanceJobSummary(
                deleted_count=result.deleted_count,
                failed_count=result.error_count,
                claimed_count=result.claimed_count,
            ),
        )
