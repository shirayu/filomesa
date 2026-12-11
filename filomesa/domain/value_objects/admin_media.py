"""Admin media domain value objects."""

from enum import StrEnum


class AdminMediaScanRunStatus(StrEnum):
    """Admin scan run status contract."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
