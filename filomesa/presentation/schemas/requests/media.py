"""Media upload / URL request schemas."""

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_constraints import UploadPurpose
from filomesa.usecase.media.inventory_models import (
    MAX_PENDING_DELETE_KEYS,
    MediaSortOrder,
)

__all__ = ["MediaSortOrder", "UploadPurpose"]


class MediaDeleteRequest(BaseModel):
    """Request body for POST /api/media/deletions."""

    media_asset_ids: list[MediaAssetId] = Field(min_length=1, max_length=MAX_PENDING_DELETE_KEYS)


class MediaPendingDeleteRequest(BaseModel):
    """Request body for POST /api/media/pending/deletions."""

    media_asset_ids: list[MediaAssetId] = Field(min_length=1, max_length=MAX_PENDING_DELETE_KEYS)


class MediaCleanupRequest(BaseModel):
    """Request body for POST /api/media/cleanup."""

    delete_expired_pending: bool = False
