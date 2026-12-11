"""Media upload / URL response schemas."""

from datetime import datetime

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, MessageId, SessionId
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    OriginalFilename,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.media.inventory_models import UserMediaItemStatus


class MediaUploadResponse(BaseModel):
    """Response for POST /api/media/uploads."""

    media_asset_id: MediaAssetId
    expires_at: datetime
    content_type: str
    source_size_bytes: ByteSize
    original_variant_size_bytes: ByteSize
    processing_source: MediaProcessingSource


class MediaVariantResponseItem(BaseModel):
    """Details of a single physical variant on an asset."""

    kind: str
    content_type: str
    size_bytes: ByteSize
    image_properties: ImageProperties | None = None
    audio_properties: AudioProperties | None = None


class MediaResponseItem(BaseModel):
    """A single logical media asset in a user's inventory list."""

    media_asset_id: MediaAssetId
    status: UserMediaItemStatus
    state: MediaAssetState
    purpose: MediaPurpose
    display_name: str
    original_filename: OriginalFilename | None = None
    source_size_bytes: ByteSize | None
    original_variant_size_bytes: ByteSize
    stored_size_bytes: ByteSize
    created_at: datetime
    content_type: str | None
    expires_at: datetime | None
    preview_url: str | None
    download_url: str
    referenced_session_count: int
    image_properties: ImageProperties | None = None
    audio_properties: AudioProperties | None = None
    variants: list[MediaVariantResponseItem]


class MediaListSummary(BaseModel):
    """Aggregate stats for the listed media items."""

    total_source_size_bytes: ByteSize
    total_original_variant_size_bytes: ByteSize
    total_stored_size_bytes: ByteSize
    total_variants_count: int
    temporary_count: int
    in_use_count: int
    unreferenced_count: int
    vision_count: int
    audio_count: int
    document_count: int


class MediaListResponse(BaseModel):
    """Response for GET /api/media."""

    items: list[MediaResponseItem]
    next_cursor: str | None
    summary: MediaListSummary


class MediaReferenceResponseItem(BaseModel):
    """A single chat message that references a media asset."""

    session_id: SessionId
    session_title: str | None
    message_id: MessageId
    message_role: MessageRole
    created_at: datetime


class MediaReferencesResponse(BaseModel):
    """Response for GET /api/media/assets/{media_asset_id}/references."""

    items: list[MediaReferenceResponseItem]


class MediaDeleteResponse(BaseModel):
    """Response for POST /api/media/deletions."""

    deleted_asset_ids: list[MediaAssetId]


class MediaCleanupResponse(BaseModel):
    """Response for POST /api/media/cleanup."""

    deleted_count: int
    skipped_count: int
    next_cursor: str | None
