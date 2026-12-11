"""Admin media scan run persistence repository contract."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.admin_media import AdminMediaScanRunStatus
from filomesa.domain.value_objects.identifiers import ScanRunId, UserId
from filomesa.domain.value_objects.json_types import JsonObject


class AdminMediaScanRunCreate(BaseModel):
    """Data needed to create a scan run row."""

    model_config = ConfigDict(frozen=True)

    scan_run_id: ScanRunId
    actor_user_id: UserId
    status: AdminMediaScanRunStatus
    criteria: JsonObject
    started_at: datetime | None
    created_at: datetime


class AdminMediaScanRunUpdate(BaseModel):
    """Mutable scan run fields."""

    model_config = ConfigDict(frozen=True)

    status: AdminMediaScanRunStatus
    summary: JsonObject | None = None
    completed_at: datetime | None = None
    error_message: str | None = None


class AdminMediaScanRunRecord(BaseModel):
    """Persisted admin media scan run row."""

    model_config = ConfigDict(frozen=True)

    scan_run_id: ScanRunId
    actor_user_id: UserId
    status: AdminMediaScanRunStatus
    criteria: JsonObject
    summary: JsonObject | None
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None
    created_at: datetime


class AdminMediaScanRunListFilters(BaseModel):
    """List filters for admin media scan runs."""

    model_config = ConfigDict(frozen=True)

    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = None


class AdminMediaScanRunListPage(BaseModel):
    """Repository page for admin media scan runs."""

    model_config = ConfigDict(frozen=True)

    items: tuple[AdminMediaScanRunRecord, ...]
    next_cursor: str | None


@runtime_checkable
class AdminMediaScanRunRepositoryInterface(Protocol):
    """Repository for aggregate-only admin media scan run history."""

    async def create_scan_run(self, data: AdminMediaScanRunCreate) -> AdminMediaScanRunRecord:
        """Create a scan run row."""
        ...  # pragma: no cover

    async def update_scan_run(
        self,
        scan_run_id: ScanRunId,
        data: AdminMediaScanRunUpdate,
    ) -> AdminMediaScanRunRecord | None:
        """Update mutable scan run fields."""
        ...  # pragma: no cover

    async def get_scan_run(self, scan_run_id: ScanRunId) -> AdminMediaScanRunRecord | None:
        """Return a scan run by id."""
        ...  # pragma: no cover

    async def list_scan_runs(self, filters: AdminMediaScanRunListFilters) -> AdminMediaScanRunListPage:
        """List scan runs newest first."""
        ...  # pragma: no cover
