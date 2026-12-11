"""Admin media management endpoints."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from filomesa.domain.entities.user import User
from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunListFilters
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetSort,
    AdminMediaCleanupStatus,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds, ScanRunId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_admin_media_usecase
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.schemas.error import ADMIN_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.admin import (
    AdminMediaAssetOperationRequest,
    AdminMediaCreateScanRunRequest,
    AdminMediaDeleteOrphansRequest,
)
from filomesa.usecase.media.admin_media import AdminMediaUseCase
from filomesa.usecase.media.admin_media_models import (
    DEFAULT_ADMIN_MEDIA_LIST_LIMIT,
    DEFAULT_ORPHAN_GRACE_SECONDS,
    DEFAULT_ORPHAN_SCAN_MAX_PAGES,
    MAX_ADMIN_MEDIA_LIST_LIMIT,
    AdminMediaAssetListRequest,
    AdminMediaAssetListResponse,
    AdminMediaOperationResponse,
    AdminMediaOrphanListRequest,
    AdminMediaOrphanListResponse,
    AdminMediaOrphanSort,
    AdminMediaScanRunListResponse,
    AdminMediaScanRunResponse,
)
from filomesa.usecase.media.admin_media_models import (
    AdminMediaAssetOperationRequest as AdminMediaAssetOperationUseCaseRequest,
)
from filomesa.usecase.media.admin_media_models import (
    AdminMediaCreateScanRunRequest as AdminMediaCreateScanRunUseCaseRequest,
)
from filomesa.usecase.media.admin_media_models import (
    AdminMediaDeleteOrphansRequest as AdminMediaDeleteOrphansUseCaseRequest,
)

router = APIRouter(prefix=f"{APIPrefix.API}/admin", tags=[APITag.ADMIN])
admin_only = AccessControl(permit={UserRole.ADMIN})


@router.get(
    APIRoute.ADMIN_MEDIA_ASSETS,
    response_model=AdminMediaAssetListResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def list_admin_media_assets(
    owner_user_id: UserId | None = Query(default=None),
    state: MediaAssetState | None = Query(default=None),
    reference_status: AdminMediaReferenceStatus | None = Query(default=None),
    created_before: datetime | None = Query(default=None),
    created_after: datetime | None = Query(default=None),
    cleanup_status: AdminMediaCleanupStatus | None = Query(default=None),
    limit: int = Query(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=MAX_ADMIN_MEDIA_LIST_LIMIT),
    cursor: str | None = Query(default=None),
    sort: AdminMediaAssetSort = Query(default=AdminMediaAssetSort.CREATED_DESC),
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaAssetListResponse:
    """List DB-backed media assets across owners."""
    _require_user_id(current_admin)
    return await usecase.list_assets(
        AdminMediaAssetListRequest(
            owner_user_id=owner_user_id,
            state=state,
            reference_status=reference_status,
            created_before=created_before,
            created_after=created_after,
            cleanup_status=cleanup_status,
            limit=limit,
            cursor=cursor,
            sort=sort,
        )
    )


@router.post(
    APIRoute.ADMIN_MEDIA_ASSETS_DELETE,
    response_model=AdminMediaOperationResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def delete_admin_media_assets(
    body: AdminMediaAssetOperationRequest,
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaOperationResponse:
    """Dry-run or delete selected DB-backed media assets."""
    actor_user_id: UserId = _require_user_id(current_admin)
    return await usecase.delete_assets(
        AdminMediaAssetOperationUseCaseRequest(actor_user_id=actor_user_id, **body.model_dump())
    )


@router.post(
    APIRoute.ADMIN_MEDIA_ASSETS_RETRY_DELETING,
    response_model=AdminMediaOperationResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def retry_admin_media_deleting_assets(
    body: AdminMediaAssetOperationRequest,
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaOperationResponse:
    """Dry-run or retry selected assets already in deleting state."""
    actor_user_id: UserId = _require_user_id(current_admin)
    return await usecase.retry_deleting(
        AdminMediaAssetOperationUseCaseRequest(actor_user_id=actor_user_id, **body.model_dump())
    )


@router.get(
    APIRoute.ADMIN_MEDIA_ORPHANS,
    response_model=AdminMediaOrphanListResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def list_admin_media_orphans(
    older_than_seconds: DurationSeconds = Query(default=DEFAULT_ORPHAN_GRACE_SECONDS, ge=1),
    limit: int = Query(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=MAX_ADMIN_MEDIA_LIST_LIMIT),
    cursor: str | None = Query(default=None),
    sort: AdminMediaOrphanSort = Query(default=AdminMediaOrphanSort.LAST_MODIFIED_DESC),
    scan_max_pages: int = Query(default=DEFAULT_ORPHAN_SCAN_MAX_PAGES, ge=1, le=100),
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaOrphanListResponse:
    """List storage orphan candidates without exposing complete storage keys."""
    _require_user_id(current_admin)
    return await usecase.list_orphans(
        AdminMediaOrphanListRequest(
            older_than_seconds=older_than_seconds,
            limit=limit,
            cursor=cursor,
            sort=sort,
            scan_max_pages=scan_max_pages,
        )
    )


@router.post(
    APIRoute.ADMIN_MEDIA_ORPHANS_DELETE,
    response_model=AdminMediaOperationResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def delete_admin_media_orphans(
    body: AdminMediaDeleteOrphansRequest,
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaOperationResponse:
    """Dry-run or delete selected storage orphan candidates."""
    actor_user_id: UserId = _require_user_id(current_admin)
    return await usecase.delete_orphans(
        AdminMediaDeleteOrphansUseCaseRequest(actor_user_id=actor_user_id, **body.model_dump())
    )


@router.post(
    APIRoute.ADMIN_MEDIA_SCAN_RUNS,
    response_model=AdminMediaScanRunResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def create_admin_media_scan_run(
    body: AdminMediaCreateScanRunRequest,
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaScanRunResponse:
    """Create and execute an admin media scan run, persisting the aggregate result."""
    actor_user_id: UserId = _require_user_id(current_admin)
    return await usecase.create_scan_run(
        AdminMediaCreateScanRunUseCaseRequest(actor_user_id=actor_user_id, **body.model_dump())
    )


@router.get(
    APIRoute.ADMIN_MEDIA_SCAN_RUNS,
    response_model=AdminMediaScanRunListResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def list_admin_media_scan_runs(
    limit: int = Query(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=MAX_ADMIN_MEDIA_LIST_LIMIT),
    cursor: str | None = Query(default=None),
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaScanRunListResponse:
    """List persisted admin media scan runs."""
    _require_user_id(current_admin)
    return await usecase.list_scan_runs(AdminMediaScanRunListFilters(limit=limit, cursor=cursor))


@router.get(
    APIRoute.ADMIN_MEDIA_SCAN_RUN_BY_ID,
    response_model=AdminMediaScanRunResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
)
async def get_admin_media_scan_run(
    scan_run_id: ScanRunId,
    current_admin: User = Depends(admin_only),
    usecase: AdminMediaUseCase = Depends(get_admin_media_usecase),
) -> AdminMediaScanRunResponse:
    """Return a persisted admin media scan run."""
    _require_user_id(current_admin)
    return await usecase.get_scan_run(scan_run_id)


def _require_user_id(user: User) -> UserId:
    assert user.id is not None
    return user.id
