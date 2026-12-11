"""Durable whole-account export job contract."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds, ExportJobId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class ExportJobStatus(StrEnum):
    """Persisted export job lifecycle states."""

    PENDING = "pending"
    RUNNING = "running"
    CANCEL_REQUESTED = "cancel_requested"
    CANCELLED = "cancelled"
    DONE = "done"
    FAILED = "failed"

    @property
    def is_active(self) -> bool:
        """Whether the job can still be observed by its runner."""
        return self in {
            ExportJobStatus.PENDING,
            ExportJobStatus.RUNNING,
            ExportJobStatus.CANCEL_REQUESTED,
        }

    @property
    def is_terminal(self) -> bool:
        """Whether the job has completed its durable lifecycle."""
        return self in {
            ExportJobStatus.CANCELLED,
            ExportJobStatus.DONE,
            ExportJobStatus.FAILED,
        }


class ExportJobOutcomeCode(StrEnum):
    """Closed, safe-to-display job outcome vocabulary."""

    PROCESSING_FAILED = "processing_failed"
    SHUTDOWN_INTERRUPTED = "shutdown_interrupted"
    TOTAL_SIZE_LIMIT_REACHED = "total_size_limit_reached"


class ExportJobRecord(BaseModel):
    """Storage-independent representation of a persisted export job."""

    id: ExportJobId
    user_id: UserId
    status: ExportJobStatus
    created_at: datetime
    heartbeat_at: datetime | None = None
    completed_at: datetime | None = None
    error: ExportJobOutcomeCode | None = None
    storage_key: MediaObjectKey | None = None
    expires_at: datetime | None = None
    retention_seconds: DurationSeconds = Field(gt=0)
    archive_size_limit_bytes: ByteSize = Field(gt=0)


class NewExportJob(BaseModel):
    """Creation input whose timestamps are assigned by the database clock."""

    id: ExportJobId
    user_id: UserId
    retention_seconds: DurationSeconds = Field(gt=0)
    archive_size_limit_bytes: ByteSize = Field(gt=0)


def export_job_archive_key(job_id: ExportJobId) -> MediaObjectKey:
    """Build the deterministic storage key owned by one export job."""
    return MediaObjectKey.parse(f"exports/{job_id}.zip")
