"""Maintenance job contracts for domain and use case layers."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field

MaintenanceJobRunId = Annotated[str, Field(min_length=1)]


class MaintenanceJobStatus(StrEnum):
    """Maintenance job execution status vocabulary."""

    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"
    CANCELLED = "cancelled"


class MaintenanceJobContext(BaseModel):
    """Context for one maintenance job run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    started_at: datetime
    maintenance_run_token: MaintenanceJobRunId


class MaintenanceJobResult(BaseModel):
    """Maintenance job result returned by normal job completion."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: MaintenanceJobStatus
    processed_count: int = Field(default=0, ge=0)
    error_count: int = Field(default=0, ge=0)
    message: str | None = None
    summary: MaintenanceJobSummary | None = None


class MaintenanceJobSummary(BaseModel):
    """Structured operational counts for one maintenance job run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    deleted_count: int = Field(default=0, ge=0)
    skipped_count: int = Field(default=0, ge=0)
    failed_count: int = Field(default=0, ge=0)
    expired_pending_count: int = Field(default=0, ge=0)
    orphaned_count: int = Field(default=0, ge=0)
    claimed_count: int = Field(default=0, ge=0)
    scanned_count: int = Field(default=0, ge=0)
    pages_processed: int = Field(default=0, ge=0)


class MaintenanceJob(Protocol):
    """Protocol implemented by maintenance job use cases."""

    @property
    def name(self) -> str:
        """Stable job name used by schedulers and telemetry."""
        ...  # pragma: no cover

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        """Run the maintenance job once."""
        ...  # pragma: no cover
