"""Configuration model for the expired runtime record cleanup job."""

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.identifiers import DurationSeconds, RetentionDays


class CleanupExpiredRuntimeRecordsJobSettings(BaseModel):
    """Settings for the expired and orphaned runtime record cleanup job."""

    enabled: bool = Field(..., description="Enable expired runtime record cleanup")
    interval_seconds: DurationSeconds = Field(
        ..., gt=0, description="Interval between expired runtime record cleanup runs in seconds"
    )
    startup_delay_seconds: DurationSeconds = Field(
        ..., ge=0, description="Delay before the first expired runtime record cleanup run in seconds"
    )
    timeout_seconds: DurationSeconds = Field(
        ..., gt=0, description="Timeout for one expired runtime record cleanup run in seconds"
    )
    batch_limit: int = Field(..., gt=0, description="Maximum rows deleted per target in one cleanup run")
    device_info_retention_days: RetentionDays | None = Field(
        ..., gt=0, description="Delete orphaned device labels older than this many days; unset keeps them"
    )
    model_lease_retention_days: RetentionDays | None = Field(
        ..., gt=0, description="Delete leases expired for at least this many days; unset keeps them"
    )
    auth_session_retention_days: RetentionDays | None = Field(
        ..., gt=0, description="Delete sessions expired for at least this many days; unset keeps them"
    )
