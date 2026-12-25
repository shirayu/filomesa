"""Maintenance configuration models."""

from typing import Final, Self

from pydantic import BaseModel, Field, model_validator

from filomesa.domain.value_objects.identifiers import DurationSeconds, RetentionDays
from filomesa.infrastructure.config.bounded_offload import ImageTransformerSettings, PasswordHasherSettings
from filomesa.infrastructure.config.maintenance_runtime_records import CleanupExpiredRuntimeRecordsJobSettings

DEFAULT_SHUTDOWN_GRACE_SECONDS: Final[int] = 10


class CleanupOldSessionsJobSettings(BaseModel):
    """Settings for the old chat session cleanup maintenance job."""

    enabled: bool = Field(
        ...,
        description="Enable old chat session cleanup",
    )
    interval_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Interval between old chat session cleanup runs in seconds",
    )
    startup_delay_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Delay before the first old chat session cleanup run in seconds",
    )
    timeout_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Timeout for one old chat session cleanup run in seconds",
    )
    batch_limit: int = Field(
        ...,
        gt=0,
        description="Maximum number of sessions processed by one cleanup run",
    )
    retention_days: RetentionDays | None = Field(
        ...,
        gt=0,
        description="Delete sessions older than this many days; unset keeps the job non-destructive",
    )


class CleanupExpiredPendingMediaJobSettings(BaseModel):
    """Settings for the expired pending media cleanup maintenance job."""

    enabled: bool = Field(
        ...,
        description="Enable expired pending media cleanup",
    )
    interval_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Interval between expired pending media cleanup runs in seconds",
    )
    startup_delay_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Delay before the first expired pending media cleanup run in seconds",
    )
    timeout_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Timeout for one expired pending media cleanup run in seconds",
    )
    pending_retention_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Delete pending objects older than this many seconds",
    )
    page_limit: int = Field(
        ...,
        gt=0,
        description="Maximum objects fetched per storage listing page",
    )
    expired_pending_warning_threshold: int = Field(
        ...,
        ge=1,
        description="Warn when one run finds at least this many expired pending objects",
    )


class ScanMediaIntegrityJobSettings(BaseModel):
    """Settings for the media integrity scan maintenance job."""

    enabled: bool = Field(
        ...,
        description="Enable media integrity scan",
    )
    interval_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Interval between media integrity scan runs in seconds",
    )
    startup_delay_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Delay before the first media integrity scan run in seconds",
    )
    timeout_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Timeout for one media integrity scan run in seconds",
    )
    scan_max_pages: int | None = Field(
        ...,
        gt=0,
        description="Maximum number of storage listing pages per scan run; None means unlimited",
    )
    page_limit: int = Field(
        ...,
        gt=0,
        description="Maximum objects fetched per storage listing page",
    )


class CleanupOrphanedMediaJobSettings(BaseModel):
    """Settings for the DB-driven orphaned media asset cleanup maintenance job.

    interval_seconds is a poll cadence, not a deletion completion deadline: a run
    walks candidate pages until its claim batch is full or one full inventory pass
    completes, so actual reclaim time depends on candidate volume and claim_retry_seconds.
    """

    enabled: bool = Field(
        ...,
        description="Enable orphaned media asset cleanup",
    )
    interval_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Poll cadence between orphaned media cleanup runs in seconds; not a deletion completion deadline",
    )
    startup_delay_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Delay before the first orphaned media cleanup run in seconds",
    )
    timeout_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Timeout for one orphaned media cleanup run in seconds",
    )
    candidate_page_limit: int = Field(
        ...,
        gt=0,
        description="Maximum candidate assets fetched per DB page",
    )
    claim_batch_limit: int = Field(
        ...,
        gt=0,
        description="Maximum assets claimed for deletion per run",
    )
    claim_retry_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Reclaim a DELETING asset owned by this job after this many seconds without completion",
    )
    orphaned_warning_threshold: int = Field(
        ...,
        ge=1,
        description="Warn when one run claims at least this many orphan candidates",
    )

    @model_validator(mode="after")
    def validate_claim_retry_exceeds_timeout(self) -> Self:
        """Require the stale-claim retry window to outlive one run's own timeout."""
        if self.claim_retry_seconds <= self.timeout_seconds:
            raise ValueError("claim_retry_seconds must be greater than timeout_seconds")
        return self


class CleanupExpiredTemporaryAssetsJobSettings(BaseModel):
    """Settings for the DB-driven expired temporary media asset cleanup job."""

    enabled: bool = Field(
        ...,
        description="Enable DB-driven expired temporary media asset cleanup",
    )
    interval_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Interval between cleanup runs in seconds",
    )
    startup_delay_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Delay before the first cleanup run in seconds",
    )
    timeout_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Timeout for one cleanup run in seconds",
    )
    batch_size: int = Field(
        ...,
        gt=0,
        description="Maximum number of assets claimed per run",
    )


class CleanupExpiredBrowserCheckUsersJobSettings(BaseModel):
    """Settings for recovery of expired browser-check users."""

    enabled: bool = Field(..., description="Enable expired browser-check user cleanup")
    interval_seconds: DurationSeconds = Field(..., gt=0, description="Interval between cleanup runs")
    startup_delay_seconds: DurationSeconds = Field(..., ge=0, description="Delay before the first cleanup run")
    timeout_seconds: DurationSeconds = Field(..., gt=0, description="Timeout for one cleanup run")
    batch_size: int = Field(..., gt=0, description="Maximum number of users processed per run")


class ModelLeaseSchedulerJobSettings(BaseModel):
    """Settings for the backend model lease keep-alive scheduler job."""

    enabled: bool = Field(
        ...,
        description="Enable the backend model lease keep-alive scheduler",
    )
    interval_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Provider keep-alive cadence in seconds; fixed by the model-lease runtime contract",
    )
    startup_delay_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Delay before the first keep-alive aggregation run in seconds",
    )
    timeout_seconds: DurationSeconds = Field(
        ...,
        gt=0,
        description="Timeout for one keep-alive aggregation run in seconds",
    )


class MaintenanceSettings(BaseModel):
    """Maintenance scheduler and job settings."""

    enabled: bool = Field(
        ...,
        description="Enable in-process maintenance scheduler",
    )
    shutdown_grace_seconds: DurationSeconds = Field(
        ...,
        ge=0,
        description="Grace period for maintenance scheduler and background task shutdown",
    )
    export_job_heartbeat_interval_seconds: DurationSeconds = Field(..., gt=0)
    export_job_stale_after_seconds: DurationSeconds = Field(..., gt=0)
    image_transformer: ImageTransformerSettings = Field(
        ...,
        description="Bounded image transformation service settings",
    )
    password_hasher: PasswordHasherSettings = Field(
        ...,
        description="Bounded async password hash/verify offload service settings",
    )
    cleanup_old_sessions: CleanupOldSessionsJobSettings = Field(
        ...,
        description="Old chat session cleanup job settings",
    )
    cleanup_expired_pending_media: CleanupExpiredPendingMediaJobSettings = Field(
        ...,
        description="Expired pending media cleanup job settings",
    )
    scan_media_integrity: ScanMediaIntegrityJobSettings = Field(
        ...,
        description="Media integrity scan job settings",
    )
    cleanup_orphaned_media: CleanupOrphanedMediaJobSettings = Field(
        ...,
        description="Orphaned media cleanup job settings",
    )
    cleanup_expired_temporary_assets: CleanupExpiredTemporaryAssetsJobSettings = Field(
        ...,
        description="DB-driven expired temporary media asset cleanup job settings",
    )
    cleanup_expired_browser_check_users: CleanupExpiredBrowserCheckUsersJobSettings = Field(
        ..., description="Expired browser-check user cleanup job settings"
    )
    cleanup_expired_runtime_records: CleanupExpiredRuntimeRecordsJobSettings = Field(
        ..., description="Expired and orphaned runtime record cleanup job settings"
    )
    model_lease_scheduler: ModelLeaseSchedulerJobSettings = Field(
        ...,
        description="Backend model lease keep-alive scheduler job settings",
    )

    @model_validator(mode="after")
    def validate_export_job_stale_window(self) -> Self:
        if self.export_job_stale_after_seconds <= max(
            3 * self.export_job_heartbeat_interval_seconds,
            self.shutdown_grace_seconds,
        ):
            raise ValueError("export job stale window must exceed heartbeat and shutdown windows")
        return self
