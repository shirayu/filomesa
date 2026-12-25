"""Database-owned maintenance execution settings."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import DurationSeconds, RetentionDays


class CleanupOldSessionsExecutionSettings(BaseModel):
    """Execution limits for stale chat-session cleanup."""

    model_config = ConfigDict(extra="forbid")

    batch_limit: int = Field(default=100, gt=0, description="Maximum sessions processed by one cleanup run")
    retention_days: RetentionDays | None = Field(
        default=None,
        gt=0,
        description="Delete sessions older than this many days; unset keeps the job non-destructive",
    )


class CleanupExpiredPendingMediaExecutionSettings(BaseModel):
    """Execution limits for expired pending media cleanup."""

    model_config = ConfigDict(extra="forbid")

    pending_retention_seconds: DurationSeconds = Field(
        default=24 * 3600,
        gt=0,
        description="Delete pending objects older than this many seconds",
    )
    page_limit: int = Field(default=100, gt=0, description="Maximum objects fetched per storage listing page")
    expired_pending_warning_threshold: int = Field(
        default=10,
        ge=1,
        description="Warn when one run finds at least this many expired pending objects",
    )


class ScanMediaIntegrityExecutionSettings(BaseModel):
    """Execution limits for media integrity scans."""

    model_config = ConfigDict(extra="forbid")

    scan_max_pages: int | None = Field(
        default=None,
        gt=0,
        description="Maximum storage listing pages per scan run; None means unlimited",
    )
    page_limit: int = Field(default=100, gt=0, description="Maximum objects fetched per storage listing page")


class CleanupOrphanedMediaExecutionSettings(BaseModel):
    """Execution limits for DB-driven orphaned media cleanup."""

    model_config = ConfigDict(extra="forbid")

    candidate_page_limit: int = Field(default=100, gt=0, description="Maximum candidate assets fetched per DB page")
    claim_batch_limit: int = Field(default=200, gt=0, description="Maximum assets claimed for deletion per run")
    claim_retry_seconds: DurationSeconds = Field(
        default=15 * 60,
        gt=0,
        description="Reclaim a DELETING asset after this many seconds without completion",
    )
    orphaned_warning_threshold: int = Field(
        default=10,
        ge=1,
        description="Warn when one run claims at least this many orphan candidates",
    )


class CleanupExpiredTemporaryAssetsExecutionSettings(BaseModel):
    """Execution limits for expired temporary media cleanup."""

    model_config = ConfigDict(extra="forbid")

    batch_size: int = Field(default=200, gt=0, description="Maximum assets claimed per run")


class CleanupExpiredBrowserCheckUsersExecutionSettings(BaseModel):
    """Execution limits for expired browser-check user cleanup."""

    model_config = ConfigDict(extra="forbid")

    batch_size: int = Field(default=100, gt=0, description="Maximum users processed per run")


class CleanupExpiredRuntimeRecordsExecutionSettings(BaseModel):
    """Execution limits for expired and orphaned runtime record cleanup."""

    model_config = ConfigDict(extra="forbid")

    batch_limit: int = Field(default=500, gt=0, description="Maximum rows deleted per target in one cleanup run")
    device_info_retention_days: RetentionDays | None = Field(
        default=None,
        gt=0,
        description="Delete orphaned device labels older than this many days; unset keeps them",
    )
    model_lease_retention_days: RetentionDays | None = Field(
        default=None,
        gt=0,
        description="Delete leases expired for at least this many days; unset keeps them",
    )
    auth_session_retention_days: RetentionDays | None = Field(
        default=None,
        gt=0,
        description="Delete sessions expired for at least this many days; unset keeps them",
    )


class MaintenanceExecutionSettings(BaseModel):
    """Database-owned execution values for maintenance jobs."""

    model_config = ConfigDict(extra="forbid")

    cleanup_old_sessions: CleanupOldSessionsExecutionSettings = Field(
        default_factory=CleanupOldSessionsExecutionSettings
    )
    cleanup_expired_pending_media: CleanupExpiredPendingMediaExecutionSettings = Field(
        default_factory=CleanupExpiredPendingMediaExecutionSettings
    )
    scan_media_integrity: ScanMediaIntegrityExecutionSettings = Field(
        default_factory=ScanMediaIntegrityExecutionSettings
    )
    cleanup_orphaned_media: CleanupOrphanedMediaExecutionSettings = Field(
        default_factory=CleanupOrphanedMediaExecutionSettings
    )
    cleanup_expired_temporary_assets: CleanupExpiredTemporaryAssetsExecutionSettings = Field(
        default_factory=CleanupExpiredTemporaryAssetsExecutionSettings
    )
    cleanup_expired_browser_check_users: CleanupExpiredBrowserCheckUsersExecutionSettings = Field(
        default_factory=CleanupExpiredBrowserCheckUsersExecutionSettings
    )
    cleanup_expired_runtime_records: CleanupExpiredRuntimeRecordsExecutionSettings = Field(
        default_factory=CleanupExpiredRuntimeRecordsExecutionSettings
    )
