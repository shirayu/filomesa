"""Media upload, URL signing, and user media management endpoints."""

from __future__ import annotations

import hashlib
import io
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Query, Request, Response, UploadFile

from filomesa.domain.entities.user import User
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.value_objects.identifiers import DurationSeconds, MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaProcessingSource, MediaPurpose, MediaRepresentation
from filomesa.domain.value_objects.media_constraints import upload_max_bytes
from filomesa.domain.value_objects.media_upload_observability import (
    MediaUploadFailureCategory,
    classify_media_upload_failure,
)
from filomesa.infrastructure.error_context import get_or_create_error_runtime_context
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import MEDIA_API_PREFIX, APIRoute, APITag
from filomesa.presentation.dependencies.media_dependencies import (
    get_list_user_media_usecase,
    get_media_content_usecase,
    get_media_references_usecase,
    get_upload_media_usecase,
)
from filomesa.presentation.media_response_mapper import build_media_list_response, build_media_references_response
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.media import MediaSortOrder, UploadPurpose
from filomesa.presentation.schemas.responses.media import (
    MediaListResponse,
    MediaReferencesResponse,
    MediaUploadResponse,
)
from filomesa.usecase.media.get_media_content import GetMediaContentUseCase
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCase
from filomesa.usecase.media.inventory import (
    ListUserMediaUseCase,
)
from filomesa.usecase.media.inventory_models import (
    DEFAULT_USER_MEDIA_PAGE_LIMIT,
    MAX_USER_MEDIA_PAGE_LIMIT,
    ListUserMediaUseCaseRequest,
    UserMediaItemStatus,
)
from filomesa.usecase.media.upload_media import UploadMediaUseCase

router = APIRouter(prefix=MEDIA_API_PREFIX, tags=[APITag.MEDIA])
logger = logging.getLogger(__name__)


@router.post(
    APIRoute.MEDIA_UPLOADS,
    response_model=MediaUploadResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def upload_media(
    request: Request,
    file: UploadFile,
    purpose: UploadPurpose = Form(...),
    processing_source: MediaProcessingSource = Form(MediaProcessingSource.RAW),
    current_user: User = Depends(get_current_user),
    usecase: UploadMediaUseCase = Depends(get_upload_media_usecase),
) -> MediaUploadResponse:
    """Upload a media file to pending storage."""
    assert current_user.id is not None
    content_type = file.content_type or "application/octet-stream"
    raw = await file.read(upload_max_bytes(purpose) + 1)
    pending_retention_seconds: DurationSeconds = (
        request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds
    )
    expires_at = datetime.now(UTC) + timedelta(seconds=pending_retention_seconds)
    try:
        result = await usecase.execute(
            user_id=current_user.id,
            purpose=purpose,
            content_type=content_type,
            source_size_bytes=len(raw),
            data=io.BytesIO(raw),
            filename=file.filename or "file",
            expires_at=expires_at,
            processing_source=processing_source,
        )
    except AppException as exc:
        request.state.media_upload_failure_logged = True
        _log_media_upload_failure(
            exc=exc,
            user_id=current_user.id,
            purpose=purpose,
            processing_source=processing_source,
            occurrence_context=get_or_create_error_runtime_context(request).occurrence,
        )
        raise
    except Exception:
        request.state.media_upload_failure_logged = True
        occurrence = get_or_create_error_runtime_context(request).occurrence
        logger.exception(
            "Media upload failed",
            extra={
                **occurrence.to_log_fields(),
                "upload_failure_category": MediaUploadFailureCategory.INTERNAL.value,
                "user_id": str(current_user.id),
                "purpose": purpose.value,
                "processing_source": processing_source.value,
            },
        )
        raise
    return MediaUploadResponse(
        media_asset_id=result.media_asset_id,
        expires_at=result.expires_at,
        content_type=result.content_type,
        source_size_bytes=result.source_size_bytes,
        original_variant_size_bytes=result.original_variant_size_bytes,
        processing_source=result.processing_source,
    )


def _log_media_upload_failure(
    *,
    exc: AppException,
    user_id: UserId,
    purpose: UploadPurpose,
    processing_source: MediaProcessingSource,
    occurrence_context: ErrorOccurrenceContext,
) -> None:
    # Keep endpoint-level details without duplicating the global upload failure log.
    category = classify_media_upload_failure(exc.error_code)
    logger.warning(
        "Media upload failed",
        extra={
            **occurrence_context.to_log_fields(),
            "upload_failure_category": category.value,
            "error_code": exc.error_code.value,
            "error_category": exc.category.value,
            "user_id": str(user_id),
            "purpose": purpose.value,
            "processing_source": processing_source.value,
        },
    )


@router.get(
    APIRoute.MEDIA_CONTENT,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
async def get_media_content(
    request: Request,
    media_asset_id: MediaAssetId,
    representation: MediaRepresentation,
    current_user: User = Depends(get_current_user),
    usecase: GetMediaContentUseCase = Depends(get_media_content_usecase),
) -> Response:
    """Return an authenticated logical representation of a media asset."""
    assert current_user.id is not None
    result = await usecase.execute(
        user_id=current_user.id,
        media_asset_id=media_asset_id,
        representation=representation,
    )
    etag = f'"{hashlib.sha256(result.data).hexdigest()}"'
    headers = {
        "Cache-Control": "private, no-cache",
        "Vary": "Cookie, Authorization",
        "ETag": etag,
    }
    if representation is MediaRepresentation.DOWNLOAD:
        headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(result.download_filename, safe='')}"
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=result.data, media_type=result.content_type, headers=headers)


@router.get(
    APIRoute.MEDIA_REFERENCES,
    response_model=MediaReferencesResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
async def get_media_references(
    media_asset_id: MediaAssetId,
    current_user: User = Depends(get_current_user),
    usecase: GetMediaReferencesUseCase = Depends(get_media_references_usecase),
) -> MediaReferencesResponse:
    """List the chat sessions/messages that reference a media asset."""
    assert current_user.id is not None
    result = await usecase.execute(user_id=current_user.id, media_asset_id=media_asset_id)
    return build_media_references_response(result)


@router.get(
    APIRoute.MEDIA_LIST,
    response_model=MediaListResponse,
    responses={
        401: {"model": ErrorResponse},
    },
)
async def list_user_media(
    request: Request,
    status: UserMediaItemStatus | None = Query(default=None),
    purpose: MediaPurpose | None = Query(default=None),
    sort: MediaSortOrder = Query(default=MediaSortOrder.CREATED_DESC),
    limit: int = Query(default=DEFAULT_USER_MEDIA_PAGE_LIMIT, ge=1, le=MAX_USER_MEDIA_PAGE_LIMIT),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    usecase: ListUserMediaUseCase = Depends(get_list_user_media_usecase),
) -> MediaListResponse:
    """List current user's media objects with status and metadata."""
    assert current_user.id is not None
    pending_retention_seconds: DurationSeconds = (
        request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds
    )
    result = await usecase.execute(
        ListUserMediaUseCaseRequest(
            user_id=current_user.id,
            status=status,
            purpose=purpose,
            sort=sort,
            limit=limit,
            cursor=cursor,
            pending_retention_seconds=pending_retention_seconds,
        )
    )
    return build_media_list_response(result)
