"""Admin response schemas for maintenance execution settings."""

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import DurationSeconds, RetentionDays


class ImageTransformerSettingsResponse(BaseModel):
    """Response schema for the bounded image transformation service settings."""

    max_workers: int
    queue_limit: int
    acquire_timeout: float
    transform_timeout: float


class PasswordHasherSettingsResponse(BaseModel):
    """Response schema for the bounded password hash/verify offload service settings."""

    max_workers: int
    queue_limit: int
    acquire_timeout: float
    call_timeout: float


class CleanupOldSessionsJobSettingsResponse(BaseModel):
    """Response schema for the old chat session cleanup job settings."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    batch_limit: int
    retention_days: RetentionDays | None


class CleanupExpiredPendingMediaJobSettingsResponse(BaseModel):
    """Response schema for the expired pending media cleanup job settings."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    pending_retention_seconds: DurationSeconds
    page_limit: int
    expired_pending_warning_threshold: int


class ScanMediaIntegrityJobSettingsResponse(BaseModel):
    """Response schema for the media integrity scan job settings."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    scan_max_pages: int | None
    page_limit: int


class CleanupOrphanedMediaJobSettingsResponse(BaseModel):
    """Response schema for the DB-driven orphaned media asset cleanup job settings."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    candidate_page_limit: int
    claim_batch_limit: int
    claim_retry_seconds: DurationSeconds
    orphaned_warning_threshold: int


class CleanupExpiredTemporaryAssetsJobSettingsResponse(BaseModel):
    """Response schema for the DB-driven expired temporary media asset cleanup job settings."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    batch_size: int


class CleanupExpiredBrowserCheckUsersJobSettingsResponse(BaseModel):
    """Response schema for expired browser-check user cleanup."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    batch_size: int


class CleanupExpiredRuntimeRecordsJobSettingsResponse(BaseModel):
    """Response schema for expired and orphaned runtime record cleanup."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds
    batch_limit: int
    device_info_retention_days: RetentionDays | None
    model_lease_retention_days: RetentionDays | None
    auth_session_retention_days: RetentionDays | None


class ModelLeaseSchedulerJobSettingsResponse(BaseModel):
    """Response schema for the backend model lease keep-alive scheduler job settings."""

    enabled: bool
    interval_seconds: DurationSeconds
    startup_delay_seconds: DurationSeconds
    timeout_seconds: DurationSeconds


class MaintenanceSettingsResponse(BaseModel):
    """Response schema for maintenance scheduler and job settings.

    Explicit allowlist mapping of every ``MaintenanceSettings`` field; none of
    these values are secret, so the full set is intentionally public. See
    ``tests/unit/presentation/schemas/test_maintenance_settings_response_inventory.py``
    for the reviewed field inventory that keeps this response and the
    ``MaintenanceSettings`` source in sync.
    """

    enabled: bool
    shutdown_grace_seconds: DurationSeconds
    export_job_heartbeat_interval_seconds: DurationSeconds
    export_job_stale_after_seconds: DurationSeconds
    image_transformer: ImageTransformerSettingsResponse
    password_hasher: PasswordHasherSettingsResponse
    cleanup_old_sessions: CleanupOldSessionsJobSettingsResponse
    cleanup_expired_pending_media: CleanupExpiredPendingMediaJobSettingsResponse
    scan_media_integrity: ScanMediaIntegrityJobSettingsResponse
    cleanup_orphaned_media: CleanupOrphanedMediaJobSettingsResponse
    cleanup_expired_temporary_assets: CleanupExpiredTemporaryAssetsJobSettingsResponse
    cleanup_expired_browser_check_users: CleanupExpiredBrowserCheckUsersJobSettingsResponse
    cleanup_expired_runtime_records: CleanupExpiredRuntimeRecordsJobSettingsResponse
    model_lease_scheduler: ModelLeaseSchedulerJobSettingsResponse
