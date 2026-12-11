"""Tests for media maintenance jobs."""

import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobStatus
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.usecase.export.cleanup_expired_archives import (
    CleanupExpiredExportArchivesUseCase,
    CleanupExpiredExportArchivesUseCaseResult,
)
from filomesa.usecase.maintenance.media_jobs import (
    CleanupExpiredExportArchivesJob,
    CleanupExpiredPendingMediaJob,
    CleanupExpiredTemporaryAssetsJob,
    CleanupOrphanedMediaJob,
    ScanMediaIntegrityJob,
)
from filomesa.usecase.media.maintenance import (
    CleanupExpiredPendingMediaUseCase,
    CleanupExpiredPendingMediaUseCaseResult,
    CleanupExpiredTemporaryAssetsUseCase,
    CleanupExpiredTemporaryAssetsUseCaseResult,
    CleanupOrphanedMediaAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCaseResult,
    ScanMediaIntegrityUseCase,
    ScanMediaIntegrityUseCaseResult,
)


def _execution_settings(**updates: object) -> MaintenanceExecutionSettings:
    """Build execution settings with one job region overridden for a test."""
    return MaintenanceExecutionSettings().model_copy(update=updates)


@pytest.mark.asyncio
async def test_cleanup_expired_export_archives_job_combines_cleanup_and_recovery_counts() -> None:
    usecase = AsyncMock(spec=CleanupExpiredExportArchivesUseCase)
    usecase.recover_cancel_requested.return_value = (2, 1)
    usecase.execute.return_value = CleanupExpiredExportArchivesUseCaseResult(
        candidate_count=5,
        deleted_count=4,
        error_count=1,
    )
    job = CleanupExpiredExportArchivesJob(usecase_factory=lambda: usecase, batch_size=25)

    result = await job.run(MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="export-cleanup"))

    assert job.name == "cleanup_expired_export_archives"
    assert result.status is MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 6
    assert result.error_count == 2
    assert result.summary is not None
    assert result.summary.deleted_count == 6
    assert result.summary.failed_count == 2
    assert result.summary.scanned_count == 8
    usecase.recover_cancel_requested.assert_awaited_once_with(25)


@pytest.mark.asyncio
async def test_cleanup_expired_pending_media_job() -> None:
    usecase = AsyncMock(spec=CleanupExpiredPendingMediaUseCase)
    usecase.execute.return_value = CleanupExpiredPendingMediaUseCaseResult(
        deleted_count=10,
        error_count=2,
        expired_pending_count=12,
        pages_processed=3,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupExpiredPendingMediaJob(
        usecase=usecase,
        execution_settings_factory=lambda: _execution_settings(
            cleanup_expired_pending_media=MaintenanceExecutionSettings().cleanup_expired_pending_media.model_copy(
                update={
                    "pending_retention_seconds": 7200,
                    "page_limit": 200,
                    "expired_pending_warning_threshold": MediaSettingsDefaults.MAINTENANCE_WARNING_THRESHOLD,
                }
            )
        ),
    )
    result = await job.run(context)

    assert result.processed_count == 10
    assert result.error_count == 2
    assert result.message == "Pages processed: 3"
    assert result.summary is not None
    assert result.summary.deleted_count == 10
    assert result.summary.failed_count == 2
    assert result.summary.expired_pending_count == 12
    assert result.summary.pages_processed == 3

    call_request = usecase.execute.call_args.args[0]
    assert call_request.pending_retention_seconds == 7200
    assert call_request.page_limit == 200


@pytest.mark.asyncio
async def test_cleanup_expired_pending_media_job_with_zero_pages_has_no_message() -> None:
    usecase = AsyncMock(spec=CleanupExpiredPendingMediaUseCase)
    usecase.execute.return_value = CleanupExpiredPendingMediaUseCaseResult(
        deleted_count=0,
        error_count=0,
        expired_pending_count=0,
        pages_processed=0,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupExpiredPendingMediaJob(
        usecase=usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    result = await job.run(context)

    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.message is None


@pytest.mark.asyncio
async def test_scan_media_integrity_job() -> None:
    usecase = AsyncMock(spec=ScanMediaIntegrityUseCase)
    # 1. Truncated result (SKIPPED status)
    usecase.execute.return_value = ScanMediaIntegrityUseCaseResult(
        scanned_count=100,
        orphaned_storage_count=5,
        missing_storage_count=3,
        pending_count=1,
        truncated=True,
        message="Truncated message",
        pages_scanned=5,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = ScanMediaIntegrityJob(
        usecase_factory=lambda: usecase,
        execution_settings_factory=lambda: _execution_settings(
            scan_media_integrity=MaintenanceExecutionSettings().scan_media_integrity.model_copy(
                update={"scan_max_pages": 10, "page_limit": 50}
            )
        ),
    )
    result = await job.run(context)

    assert result.status == MaintenanceJobStatus.SKIPPED
    assert result.processed_count == 100
    assert result.error_count == 3
    assert result.message == "Truncated message"

    call_request = usecase.execute.call_args.args[0]
    assert call_request.scan_max_pages == 10
    assert call_request.page_limit == 50

    # 2. Non-truncated result with scanned count > 0 (SUCCESS status)
    usecase.execute.return_value = ScanMediaIntegrityUseCaseResult(
        scanned_count=10,
        orphaned_storage_count=1,
        missing_storage_count=0,
        pending_count=2,
        truncated=False,
        message=None,
        pages_scanned=1,
    )
    result = await job.run(context)
    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.message == "Scanned 10 object(s): 1 orphaned, 0 missing, 2 pending"


@pytest.mark.asyncio
async def test_cleanup_orphaned_media_job() -> None:
    usecase = AsyncMock(spec=CleanupOrphanedMediaAssetsUseCase)
    usecase.execute.return_value = CleanupOrphanedMediaAssetsUseCaseResult(
        candidate_count=53,
        blocked_count=3,
        claimed_count=50,
        retried_count=0,
        deleted_count=50,
        error_count=0,
        pages_scanned=1,
        inventory_pass_completed=True,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupOrphanedMediaJob(
        usecase_factory=lambda: usecase,
        execution_settings_factory=lambda: _execution_settings(
            cleanup_orphaned_media=MaintenanceExecutionSettings().cleanup_orphaned_media.model_copy(
                update={
                    "candidate_page_limit": 25,
                    "claim_batch_limit": 200,
                    "claim_retry_seconds": 900,
                    "orphaned_warning_threshold": MediaSettingsDefaults.MAINTENANCE_WARNING_THRESHOLD,
                }
            )
        ),
    )
    result = await job.run(context)

    assert result.processed_count == 50
    assert result.error_count == 0
    assert "claimed: 50" in (result.message or "")
    assert result.summary is not None
    assert result.summary.deleted_count == 50
    assert result.summary.skipped_count == 3
    assert result.summary.failed_count == 0
    assert result.summary.orphaned_count == 50
    assert result.summary.claimed_count == 50

    call_request = usecase.execute.call_args.args[0]
    assert call_request.candidate_page_limit == 25
    assert call_request.claim_batch_limit == 200
    assert call_request.claim_retry_seconds == 900


@pytest.mark.asyncio
async def test_cleanup_orphaned_media_job_with_zero_pages_reports_completed_pass() -> None:
    usecase = AsyncMock(spec=CleanupOrphanedMediaAssetsUseCase)
    usecase.execute.return_value = CleanupOrphanedMediaAssetsUseCaseResult(
        candidate_count=0,
        blocked_count=0,
        claimed_count=0,
        retried_count=0,
        deleted_count=0,
        error_count=0,
        pages_scanned=1,
        inventory_pass_completed=True,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupOrphanedMediaJob(
        usecase_factory=lambda: usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    result = await job.run(context)

    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.message is not None
    assert "candidates: 0" in result.message


@pytest.mark.asyncio
async def test_cleanup_expired_pending_media_job_warns_when_threshold_exceeded(
    caplog: pytest.LogCaptureFixture,
) -> None:
    usecase = AsyncMock(spec=CleanupExpiredPendingMediaUseCase)
    usecase.execute.return_value = CleanupExpiredPendingMediaUseCaseResult(
        deleted_count=9,
        error_count=1,
        expired_pending_count=10,
        pages_processed=1,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupExpiredPendingMediaJob(
        usecase=usecase,
        execution_settings_factory=lambda: _execution_settings(
            cleanup_expired_pending_media=MaintenanceExecutionSettings().cleanup_expired_pending_media.model_copy(
                update={"pending_retention_seconds": 7200, "expired_pending_warning_threshold": 10}
            )
        ),
    )
    with caplog.at_level(logging.WARNING, logger="filomesa.usecase.maintenance.media_jobs"):
        result = await job.run(context)

    assert result.summary is not None
    assert result.summary.expired_pending_count == 10
    records = [
        record
        for record in caplog.records
        if record.message == "Expired pending media cleanup exceeded warning threshold"
    ]
    assert len(records) == 1
    assert records[0].__dict__["expired_pending_count"] == 10
    assert records[0].__dict__["warning_threshold"] == 10


@pytest.mark.asyncio
async def test_cleanup_orphaned_media_job_warns_when_threshold_exceeded(
    caplog: pytest.LogCaptureFixture,
) -> None:
    usecase = AsyncMock(spec=CleanupOrphanedMediaAssetsUseCase)
    usecase.execute.return_value = CleanupOrphanedMediaAssetsUseCaseResult(
        candidate_count=13,
        blocked_count=1,
        claimed_count=12,
        retried_count=0,
        deleted_count=10,
        error_count=2,
        pages_scanned=1,
        inventory_pass_completed=True,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupOrphanedMediaJob(
        usecase_factory=lambda: usecase,
        execution_settings_factory=lambda: _execution_settings(
            cleanup_orphaned_media=MaintenanceExecutionSettings().cleanup_orphaned_media.model_copy(
                update={"orphaned_warning_threshold": 12}
            )
        ),
    )
    with caplog.at_level(logging.WARNING, logger="filomesa.usecase.maintenance.media_jobs"):
        result = await job.run(context)

    assert result.summary is not None
    assert result.summary.orphaned_count == 12
    records = [
        record
        for record in caplog.records
        if record.message == "Orphaned media asset cleanup exceeded warning threshold"
    ]
    assert len(records) == 1
    assert records[0].__dict__["claimed_count"] == 12
    assert records[0].__dict__["warning_threshold"] == 12


@pytest.mark.asyncio
async def test_cleanup_expired_temporary_assets_job_with_claims() -> None:
    usecase = AsyncMock(spec=CleanupExpiredTemporaryAssetsUseCase)
    usecase.execute.return_value = CleanupExpiredTemporaryAssetsUseCaseResult(
        claimed_count=5,
        deleted_count=4,
        error_count=1,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupExpiredTemporaryAssetsJob(
        usecase_factory=lambda: usecase,
        execution_settings_factory=lambda: _execution_settings(
            cleanup_expired_temporary_assets=MaintenanceExecutionSettings().cleanup_expired_temporary_assets.model_copy(
                update={"batch_size": 50}
            )
        ),
    )
    result = await job.run(context)

    assert result.processed_count == 4
    assert result.error_count == 1
    assert result.message == "Claimed: 5, Deleted from DB: 4, Storage errors: 1"
    assert result.summary is not None
    assert result.summary.claimed_count == 5
    assert result.summary.deleted_count == 4
    assert result.summary.failed_count == 1

    call_request = usecase.execute.call_args.args[0]
    assert call_request.batch_size == 50


@pytest.mark.asyncio
async def test_cleanup_expired_temporary_assets_job_no_claims() -> None:
    usecase = AsyncMock(spec=CleanupExpiredTemporaryAssetsUseCase)
    usecase.execute.return_value = CleanupExpiredTemporaryAssetsUseCaseResult(
        claimed_count=0,
        deleted_count=0,
        error_count=0,
    )
    context = MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="test-run")

    job = CleanupExpiredTemporaryAssetsJob(
        usecase_factory=lambda: usecase,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    result = await job.run(context)

    assert result.processed_count == 0
    assert result.error_count == 0
    assert result.message is None


def test_job_names() -> None:
    # Test name getters
    cleanup_pending = CleanupExpiredPendingMediaJob(
        usecase=AsyncMock(spec=CleanupExpiredPendingMediaUseCase),
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    assert cleanup_pending.name == "cleanup_expired_pending_media"

    scan_job = ScanMediaIntegrityJob(
        usecase_factory=lambda: AsyncMock(spec=ScanMediaIntegrityUseCase),
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    assert scan_job.name == "scan_media_integrity"

    cleanup_orphaned = CleanupOrphanedMediaJob(
        usecase_factory=lambda: AsyncMock(spec=CleanupOrphanedMediaAssetsUseCase),
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    assert cleanup_orphaned.name == "cleanup_orphaned_media"

    cleanup_temp = CleanupExpiredTemporaryAssetsJob(
        usecase_factory=lambda: AsyncMock(spec=CleanupExpiredTemporaryAssetsUseCase),
        execution_settings_factory=lambda: MaintenanceExecutionSettings(),
    )
    assert cleanup_temp.name == "cleanup_expired_temporary_assets"
