"""In-memory admin media scan run repository stub."""

from __future__ import annotations

from filomesa.domain.repositories.admin_media_scan_run_repository import (
    AdminMediaScanRunCreate,
    AdminMediaScanRunListFilters,
    AdminMediaScanRunListPage,
    AdminMediaScanRunRecord,
    AdminMediaScanRunRepositoryInterface,
    AdminMediaScanRunUpdate,
)
from filomesa.domain.value_objects.identifiers import ScanRunId


class StubAdminMediaScanRunRepository(AdminMediaScanRunRepositoryInterface):
    """In-memory scan run history repository."""

    def __init__(self) -> None:
        self.records: dict[ScanRunId, AdminMediaScanRunRecord] = {}

    async def create_scan_run(self, data: AdminMediaScanRunCreate) -> AdminMediaScanRunRecord:
        record = AdminMediaScanRunRecord(
            scan_run_id=data.scan_run_id,
            actor_user_id=data.actor_user_id,
            status=data.status,
            criteria=data.criteria,
            summary=None,
            started_at=data.started_at,
            completed_at=None,
            error_message=None,
            created_at=data.created_at,
        )
        self.records[data.scan_run_id] = record
        return record

    async def update_scan_run(
        self,
        scan_run_id: ScanRunId,
        data: AdminMediaScanRunUpdate,
    ) -> AdminMediaScanRunRecord | None:
        existing = self.records.get(scan_run_id)
        if existing is None:
            return None
        record = existing.model_copy(
            update={
                "status": data.status,
                "summary": data.summary,
                "completed_at": data.completed_at,
                "error_message": data.error_message,
            }
        )
        self.records[scan_run_id] = record
        return record

    async def get_scan_run(self, scan_run_id: ScanRunId) -> AdminMediaScanRunRecord | None:
        return self.records.get(scan_run_id)

    async def list_scan_runs(self, filters: AdminMediaScanRunListFilters) -> AdminMediaScanRunListPage:
        _ = filters.cursor
        items = sorted(self.records.values(), key=lambda item: (item.created_at, item.scan_run_id), reverse=True)
        return AdminMediaScanRunListPage(items=tuple(items[: filters.limit]), next_cursor=None)
