"""Admin media scan run use case helpers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.admin_media_scan_run_repository import (
    AdminMediaScanRunCreate,
    AdminMediaScanRunListFilters,
    AdminMediaScanRunRecord,
    AdminMediaScanRunUpdate,
)
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import ScanRunId
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.usecase.media.admin_media_models import (
    MAX_ADMIN_MEDIA_LIST_LIMIT,
    AdminMediaCreateScanRunRequest,
    AdminMediaScanRunListResponse,
    AdminMediaScanRunResponse,
    AdminMediaScanRunStatus,
    AdminMediaScanRunSummary,
)
from filomesa.usecase.media.maintenance_scan import (
    ScanMediaIntegrityUseCase,
    ScanMediaIntegrityUseCaseRequest,
    ScanMediaIntegrityUseCaseResult,
)


async def create_scan_run(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    request: AdminMediaCreateScanRunRequest,
) -> AdminMediaScanRunResponse:
    """Create, execute, and persist an aggregate-only scan run."""
    now = datetime.now(UTC)
    scan_run_id = uuid.uuid4()
    async with uow:
        created = await uow.admin_media_scan_run.create_scan_run(
            AdminMediaScanRunCreate(
                scan_run_id=scan_run_id,
                actor_user_id=request.actor_user_id,
                status=AdminMediaScanRunStatus.RUNNING,
                criteria=_scan_criteria(request),
                started_at=now,
                created_at=now,
            )
        )
        await uow.commit()
    try:
        result = await ScanMediaIntegrityUseCase(storage, uow).execute(
            ScanMediaIntegrityUseCaseRequest(
                scan_max_pages=request.limit,
                page_limit=MAX_ADMIN_MEDIA_LIST_LIMIT,
            )
        )
    except Exception as exc:
        return await _complete_scan_run(
            uow,
            created.scan_run_id,
            AdminMediaScanRunUpdate(
                status=AdminMediaScanRunStatus.FAILED,
                completed_at=datetime.now(UTC),
                error_message=str(exc)[:1000] or exc.__class__.__name__,
            ),
        )
    return await _complete_scan_run(
        uow,
        created.scan_run_id,
        AdminMediaScanRunUpdate(
            status=AdminMediaScanRunStatus.COMPLETED,
            summary=_scan_summary(result, request),
            completed_at=datetime.now(UTC),
        ),
    )


async def list_scan_runs(
    uow: UnitOfWorkInterface,
    filters: AdminMediaScanRunListFilters | None = None,
) -> AdminMediaScanRunListResponse:
    """List persisted scan runs."""
    async with uow:
        page = await uow.admin_media_scan_run.list_scan_runs(filters or AdminMediaScanRunListFilters())
    return AdminMediaScanRunListResponse(
        items=tuple(_scan_run_response(item) for item in page.items),
        next_cursor=page.next_cursor,
    )


async def get_scan_run(uow: UnitOfWorkInterface, scan_run_id: ScanRunId) -> AdminMediaScanRunResponse:
    """Return one persisted scan run."""
    async with uow:
        record = await uow.admin_media_scan_run.get_scan_run(scan_run_id)
    if record is None:
        raise AppException(ServerErrorCode.NOT_FOUND, "Admin media scan run was not found")
    return _scan_run_response(record)


async def _complete_scan_run(
    uow: UnitOfWorkInterface,
    scan_run_id: ScanRunId,
    update: AdminMediaScanRunUpdate,
) -> AdminMediaScanRunResponse:
    async with uow:
        record = await uow.admin_media_scan_run.update_scan_run(scan_run_id, update)
        await uow.commit()
    if record is None:
        raise AppException(ServerErrorCode.NOT_FOUND, "Admin media scan run was not found")
    return _scan_run_response(record)


def _scan_criteria(request: AdminMediaCreateScanRunRequest) -> JsonObject:
    return {
        "limit": request.limit,
        "include_storage_orphans": request.include_storage_orphans,
        "include_missing_storage": request.include_missing_storage,
        "include_pending_objects": request.include_pending_objects,
    }


def _scan_summary(
    result: ScanMediaIntegrityUseCaseResult,
    request: AdminMediaCreateScanRunRequest,
) -> JsonObject:
    return {
        "scanned_count": result.scanned_count,
        "orphaned_storage_count": result.orphaned_storage_count if request.include_storage_orphans else 0,
        "missing_storage_count": result.missing_storage_count if request.include_missing_storage else 0,
        "pending_count": result.pending_count if request.include_pending_objects else 0,
        "pages_scanned": result.pages_scanned,
        "truncated": result.truncated,
        "message": result.message,
    }


def _scan_run_response(record: AdminMediaScanRunRecord) -> AdminMediaScanRunResponse:
    return AdminMediaScanRunResponse(
        scan_run_id=record.scan_run_id,
        actor_user_id=record.actor_user_id,
        status=record.status,
        criteria=record.criteria,
        summary=AdminMediaScanRunSummary.model_validate(record.summary) if record.summary is not None else None,
        error_message=record.error_message,
        created_at=record.created_at,
        started_at=record.started_at,
        completed_at=record.completed_at,
    )
