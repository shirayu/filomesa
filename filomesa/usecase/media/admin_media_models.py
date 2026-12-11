"""Typed contracts for admin media use cases."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import Field, PrivateAttr, field_validator, model_validator

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetSort,
    AdminMediaCleanupStatus,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.admin_media import AdminMediaScanRunStatus
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    DurationSeconds,
    MediaAssetId,
    OperationId,
    OrphanCandidateId,
    ScanRunId,
    UserId,
)
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

DEFAULT_ADMIN_MEDIA_LIST_LIMIT = MediaSettingsDefaults.ADMIN_MEDIA_LIST_LIMIT
MAX_ADMIN_MEDIA_LIST_LIMIT = MediaSettingsDefaults.MAX_ADMIN_MEDIA_LIST_LIMIT
MAX_ADMIN_MEDIA_OPERATION_ITEMS = MediaSettingsDefaults.MAX_ADMIN_MEDIA_OPERATION_ITEMS
DEFAULT_ORPHAN_GRACE_SECONDS = MediaSettingsDefaults.ORPHAN_GRACE_SECONDS
DEFAULT_ORPHAN_SCAN_MAX_PAGES = MediaSettingsDefaults.ORPHAN_SCAN_MAX_PAGES


class AdminMediaOperationKind(StrEnum):
    """Admin media synchronous operation contract."""

    DELETE_ASSETS = "delete_assets"
    RETRY_DELETING = "retry_deleting"
    DELETE_ORPHANED_STORAGE = "delete_orphaned_storage"


class AdminMediaItemResultStatus(StrEnum):
    """Item-level operation status."""

    DELETED = "deleted"
    SKIPPED = "skipped"
    PROTECTED = "protected"
    FAILED = "failed"
    WOULD_DELETE = "would_delete"
    WOULD_SKIP = "would_skip"


class AdminMediaOrphanSort(StrEnum):
    """Supported admin orphan sort orders."""

    LAST_MODIFIED_DESC = "last_modified_desc"
    LAST_MODIFIED_ASC = "last_modified_asc"
    SIZE_DESC = "size_desc"
    SIZE_ASC = "size_asc"


class AdminMediaAssetItem(UseCaseResponse):
    """Admin media asset list item."""

    media_asset_id: MediaAssetId
    owner_user_id: UserId
    state: MediaAssetState
    purpose: MediaPurpose
    reference_status: AdminMediaReferenceStatus
    original_filename: str | None
    source_size_bytes: ByteSize | None
    stored_size_bytes: ByteSize
    variants_count: int
    referenced_session_count: int
    created_at: datetime
    expires_at: datetime | None
    unreferenced_since: datetime | None
    cleanup_status: AdminMediaCleanupStatus
    cleanup_eligible_at: datetime | None
    cleanup_retry_at: datetime | None


class AdminMediaAssetListRequest(UseCaseRequest):
    """Request to list DB-backed media assets for admins."""

    owner_user_id: UserId | None = None
    state: MediaAssetState | None = None
    reference_status: AdminMediaReferenceStatus | None = None
    created_before: datetime | None = None
    created_after: datetime | None = None
    cleanup_status: AdminMediaCleanupStatus | None = None
    limit: int = Field(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=MAX_ADMIN_MEDIA_LIST_LIMIT)
    cursor: str | None = None
    sort: AdminMediaAssetSort = AdminMediaAssetSort.CREATED_DESC


class AdminMediaAssetListResponse(UseCaseResponse):
    """Admin media asset list response."""

    items: tuple[AdminMediaAssetItem, ...]
    next_cursor: str | None


class AdminMediaStorageKeySummary(UseCaseResponse):
    """Redacted storage key summary."""

    storage_key_digest: str
    key_prefix: str
    key_suffix: str


class AdminMediaOrphanItem(UseCaseResponse):
    """Admin orphaned storage candidate item."""

    _object_key: MediaObjectKey | None = PrivateAttr(default=None)

    orphan_candidate_id: OrphanCandidateId
    storage_key: AdminMediaStorageKeySummary
    owner_user_id: UserId | None
    size_bytes: ByteSize
    last_modified: datetime

    def attach_object_key(self, key: MediaObjectKey) -> None:
        """Attach the private storage key needed for same-request deletion."""
        self._object_key = key

    def object_key(self) -> MediaObjectKey | None:
        """Return the private storage key, if this item was built in-process."""
        return self._object_key


class AdminMediaOrphanListRequest(UseCaseRequest):
    """Request to list storage objects with no DB row."""

    older_than_seconds: DurationSeconds = Field(default=DEFAULT_ORPHAN_GRACE_SECONDS, ge=1)
    limit: int = Field(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=MAX_ADMIN_MEDIA_LIST_LIMIT)
    cursor: str | None = None
    sort: AdminMediaOrphanSort = AdminMediaOrphanSort.LAST_MODIFIED_DESC
    scan_max_pages: int = Field(default=DEFAULT_ORPHAN_SCAN_MAX_PAGES, ge=1, le=100)


class AdminMediaOrphanListResponse(UseCaseResponse):
    """Admin orphaned storage list response."""

    items: tuple[AdminMediaOrphanItem, ...]
    next_cursor: str | None
    scanned_count: int
    truncated: bool


class AdminMediaAssetOperationRequest(UseCaseRequest):
    """Request for selected DB-backed asset operations."""

    actor_user_id: UserId
    dry_run: bool = False
    reason: str | None = Field(default=None, max_length=1000)
    batch_limit: int = Field(default=MAX_ADMIN_MEDIA_OPERATION_ITEMS, ge=1, le=MAX_ADMIN_MEDIA_OPERATION_ITEMS)
    media_asset_ids: tuple[MediaAssetId, ...] = Field(min_length=1, max_length=MAX_ADMIN_MEDIA_OPERATION_ITEMS)

    @field_validator("reason")
    @classmethod
    def _normalize_reason(cls, value: str | None) -> str | None:
        return _normalize_reason(value)

    @model_validator(mode="after")
    def _validate_selection_within_batch_limit(self) -> Self:
        if len(self.media_asset_ids) > self.batch_limit:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "media_asset_ids must not exceed batch_limit")
        return self


class AdminMediaDeleteOrphansRequest(UseCaseRequest):
    """Request for selected orphaned storage operations."""

    actor_user_id: UserId
    dry_run: bool = False
    reason: str | None = Field(default=None, max_length=1000)
    batch_limit: int = Field(default=MAX_ADMIN_MEDIA_OPERATION_ITEMS, ge=1, le=MAX_ADMIN_MEDIA_OPERATION_ITEMS)
    orphan_candidate_ids: tuple[OrphanCandidateId, ...] = Field(
        min_length=1, max_length=MAX_ADMIN_MEDIA_OPERATION_ITEMS
    )
    older_than_seconds: DurationSeconds = Field(default=DEFAULT_ORPHAN_GRACE_SECONDS, ge=1)
    cursor: str | None = None
    scan_max_pages: int = Field(default=DEFAULT_ORPHAN_SCAN_MAX_PAGES, ge=1, le=100)

    @field_validator("reason")
    @classmethod
    def _normalize_reason(cls, value: str | None) -> str | None:
        return _normalize_reason(value)

    @model_validator(mode="after")
    def _validate_selection_within_batch_limit(self) -> Self:
        if len(self.orphan_candidate_ids) > self.batch_limit:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "orphan_candidate_ids must not exceed batch_limit")
        return self


class AdminMediaOperationItem(UseCaseResponse):
    """Item-level operation result."""

    status: AdminMediaItemResultStatus
    media_asset_id: MediaAssetId | None = None
    orphan_candidate_id: OrphanCandidateId | None = None
    owner_user_id: UserId | None = None
    storage_key: AdminMediaStorageKeySummary | None = None
    size_bytes: ByteSize | None = None
    message: str | None = None


class AdminMediaOperationResponse(UseCaseResponse):
    """Common admin media operation response."""

    operation_id: OperationId
    operation_kind: AdminMediaOperationKind
    dry_run: bool
    matched_count: int
    deleted_count: int
    skipped_count: int
    failed_count: int
    total_size_bytes: ByteSize
    items: tuple[AdminMediaOperationItem, ...]


class AdminMediaCreateScanRunRequest(UseCaseRequest):
    """Request to start an admin media scan run."""

    actor_user_id: UserId
    reason: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=MAX_ADMIN_MEDIA_LIST_LIMIT)
    include_storage_orphans: bool = True
    include_missing_storage: bool = True
    include_pending_objects: bool = False


class AdminMediaScanRunSummary(UseCaseResponse):
    """Aggregate-only admin media scan run summary."""

    scanned_count: int
    orphaned_storage_count: int
    missing_storage_count: int
    pending_count: int
    pages_scanned: int
    truncated: bool
    message: str | None = None


class AdminMediaScanRunResponse(UseCaseResponse):
    """Admin scan run response."""

    scan_run_id: ScanRunId
    actor_user_id: UserId
    status: AdminMediaScanRunStatus
    criteria: JsonObject
    summary: AdminMediaScanRunSummary | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class AdminMediaScanRunListResponse(UseCaseResponse):
    """Admin scan run list response."""

    items: tuple[AdminMediaScanRunResponse, ...]
    next_cursor: str | None = None


def _normalize_reason(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None
