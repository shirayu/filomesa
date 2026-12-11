"""DTOs and key classification helpers for media inventory use cases."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds, MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaPurpose,
    OriginalFilename,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

DEFAULT_PENDING_RETENTION_SECONDS = MediaSettingsDefaults.PENDING_RETENTION_SECONDS
DEFAULT_USER_MEDIA_PAGE_LIMIT = MediaSettingsDefaults.USER_MEDIA_PAGE_LIMIT
MAX_USER_MEDIA_PAGE_LIMIT = MediaSettingsDefaults.MAX_USER_MEDIA_PAGE_LIMIT
MAX_PENDING_DELETE_KEYS = MediaSettingsDefaults.MAX_PENDING_DELETE_KEYS
MAX_PENDING_DELETE_BODY_BYTES = MediaSettingsDefaults.MAX_PENDING_DELETE_BODY_BYTES


class UserMediaItemStatus(StrEnum):
    """Media inventory item status contract."""

    TEMPORARY = "temporary"
    IN_USE = "in_use"
    UNREFERENCED = "unreferenced"


class MediaSortOrder(StrEnum):
    """Supported media inventory sort orders."""

    CREATED_DESC = "created_desc"
    CREATED_ASC = "created_asc"
    NAME_ASC = "name_asc"
    SIZE_DESC = "size_desc"


class MediaVariantResponseItem(UseCaseResponse):
    """Physical variant details for api representation."""

    kind: str
    content_type: str
    size_bytes: ByteSize
    image_properties: ImageProperties | None = None
    audio_properties: AudioProperties | None = None


class MediaListSummary(UseCaseResponse):
    """Aggregated media statistics for the user list."""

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


class UserMediaItem(UseCaseResponse):
    """Logical media asset listed for a user."""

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
    referenced_session_count: int
    image_properties: ImageProperties | None = None
    audio_properties: AudioProperties | None = None
    variants: tuple[MediaVariantResponseItem, ...] = Field(default_factory=tuple)


class ListUserMediaUseCaseRequest(UseCaseRequest):
    """Request to list current user's media objects."""

    user_id: UserId
    status: UserMediaItemStatus | None = None
    purpose: MediaPurpose | None = None
    sort: MediaSortOrder = MediaSortOrder.CREATED_DESC
    cursor: str | None = None
    limit: int = Field(default=DEFAULT_USER_MEDIA_PAGE_LIMIT, ge=1, le=MAX_USER_MEDIA_PAGE_LIMIT)
    pending_retention_seconds: DurationSeconds = Field(default=DEFAULT_PENDING_RETENTION_SECONDS, ge=1)


class ListUserMediaUseCaseResponse(UseCaseResponse):
    """Listed media objects for one storage page."""

    items: tuple[UserMediaItem, ...]
    next_cursor: str | None
    summary: MediaListSummary


class DeleteUserMediaUseCaseRequest(UseCaseRequest):
    """Request to delete one owned media object."""

    user_id: UserId
    key: MediaObjectKey


class DeleteUserMediaUseCaseResponse(UseCaseResponse):
    """Result of deleting one media object."""

    key: MediaObjectKey


class CleanupUserMediaUseCaseRequest(UseCaseRequest):
    """Request to clean up unused user media."""

    user_id: UserId
    limit: int = Field(default=DEFAULT_USER_MEDIA_PAGE_LIMIT, ge=1, le=MAX_USER_MEDIA_PAGE_LIMIT)
    cursor: str | None = None
    delete_orphaned_storage: bool = True
    delete_expired_pending: bool = False
    pending_retention_seconds: DurationSeconds = Field(default=DEFAULT_PENDING_RETENTION_SECONDS, ge=1)


class CleanupUserMediaUseCaseResponse(UseCaseResponse):
    """Result of a user media cleanup page."""

    deleted_count: int
    skipped_count: int
    deleted_keys: tuple[MediaObjectKey, ...]
    next_cursor: str | None
