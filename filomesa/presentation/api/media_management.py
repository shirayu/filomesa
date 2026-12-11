"""Media delete, pending delete, and maintenance cleanup endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.media_dependencies import (
    get_cleanup_user_media_usecase,
    get_delete_pending_media_usecase,
    get_delete_user_media_usecase,
)
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.media import (
    MediaCleanupRequest,
    MediaDeleteRequest,
    MediaPendingDeleteRequest,
)
from filomesa.presentation.schemas.responses.media import (
    MediaCleanupResponse,
    MediaDeleteResponse,
)
from filomesa.usecase.media.delete_media_asset import DeleteMediaAssetUseCase
from filomesa.usecase.media.delete_pending_media import DeletePendingMediaUseCase
from filomesa.usecase.media.inventory import CleanupUserMediaUseCase
from filomesa.usecase.media.inventory_models import CleanupUserMediaUseCaseRequest

router = APIRouter(prefix=f"{APIPrefix.API}/media", tags=[APITag.MEDIA])


@router.post(
    APIRoute.MEDIA_DELETE,
    response_model=MediaDeleteResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def delete_user_media(
    body: MediaDeleteRequest,
    current_user: User = Depends(get_current_user),
    usecase: DeleteMediaAssetUseCase = Depends(get_delete_user_media_usecase),
) -> MediaDeleteResponse:
    """Delete one or more owned media objects. In-use media (healthy) is rejected with 409."""
    assert current_user.id is not None
    deleted: list[MediaAssetId] = []
    for media_asset_id in body.media_asset_ids:
        result = await usecase.execute(user_id=current_user.id, media_asset_id=media_asset_id)
        deleted.append(result.media_asset_id)
    return MediaDeleteResponse(deleted_asset_ids=deleted)


@router.post(
    APIRoute.MEDIA_PENDING_DELETE,
    response_model=MediaDeleteResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def delete_pending_media(
    body: MediaPendingDeleteRequest,
    current_user: User = Depends(get_current_user),
    usecase: DeletePendingMediaUseCase = Depends(get_delete_pending_media_usecase),
) -> MediaDeleteResponse:
    """Delete temporary media objects as idempotent best-effort cleanup."""
    assert current_user.id is not None
    result = await usecase.execute(user_id=current_user.id, media_asset_ids=body.media_asset_ids)
    return MediaDeleteResponse(deleted_asset_ids=list(result.deleted_asset_ids))


@router.post(
    APIRoute.MEDIA_CLEANUP,
    response_model=MediaCleanupResponse,
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def cleanup_user_media(
    body: MediaCleanupRequest,
    current_user: User = Depends(get_current_user),
    usecase: CleanupUserMediaUseCase = Depends(get_cleanup_user_media_usecase),
) -> MediaCleanupResponse:
    """Delete orphaned (and optionally expired pending) media in a single page."""
    assert current_user.id is not None
    result = await usecase.execute(
        CleanupUserMediaUseCaseRequest(
            user_id=current_user.id,
            delete_orphaned_storage=True,
            delete_expired_pending=body.delete_expired_pending,
        )
    )
    return MediaCleanupResponse(
        deleted_count=result.deleted_count,
        skipped_count=result.skipped_count,
        next_cursor=result.next_cursor,
    )
