"""Media upload / URL request schemas."""

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaPurpose
from filomesa.domain.value_objects.media_constraints import UploadPurpose
from filomesa.usecase.media.inventory_models import (
    DEFAULT_USER_MEDIA_PAGE_LIMIT,
    MAX_PENDING_DELETE_KEYS,
    MAX_USER_MEDIA_PAGE_LIMIT,
    MediaSortOrder,
    UserMediaItemStatus,
)

__all__ = ["MediaSortOrder", "UploadPurpose"]


class MediaListQuery(BaseModel):
    """Query parameters for GET /api/media."""

    status: UserMediaItemStatus | None = None
    purpose: MediaPurpose | None = None
    sort: MediaSortOrder = MediaSortOrder.CREATED_DESC
    limit: int = Field(default=DEFAULT_USER_MEDIA_PAGE_LIMIT, ge=1, le=MAX_USER_MEDIA_PAGE_LIMIT)
    cursor: str | None = None


class MediaDeleteRequest(BaseModel):
    """Request body for POST /api/media/deletions."""

    media_asset_ids: list[MediaAssetId] = Field(min_length=1, max_length=MAX_PENDING_DELETE_KEYS)


class MediaPendingDeleteRequest(BaseModel):
    """Request body for POST /api/media/pending/deletions."""

    media_asset_ids: list[MediaAssetId] = Field(min_length=1, max_length=MAX_PENDING_DELETE_KEYS)


class MediaCleanupRequest(BaseModel):
    """Request body for POST /api/media/cleanup."""

    delete_expired_pending: bool = False
