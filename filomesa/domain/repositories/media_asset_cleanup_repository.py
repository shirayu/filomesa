"""Media asset aggregate cleanup repository contract.

Separated from MediaAssetRepositoryInterface so that use cases that only
perform writes (upload) are not forced to depend on cleanup-specific methods.
"""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class AdminMediaReferenceStatus(StrEnum):
    """Admin media reference status independent of asset lifecycle state."""

    IN_USE = "in_use"
    UNREFERENCED = "unreferenced"


class AdminMediaCleanupStatus(StrEnum):
    """Backend-computed DB media asset cleanup status for admin observability.

    Derived server-side from asset state, unreferenced_since, and the
    effective media cleanup policy for the asset's owner; the frontend only
    displays this value and never recomputes it.
    """

    NOT_SCHEDULED = "not_scheduled"
    WAITING = "waiting"
    BLOCKED = "blocked"
    ELIGIBLE = "eligible"
    DELETING = "deleting"


class AdminMediaAssetSort(StrEnum):
    """Supported admin asset sort orders."""

    CREATED_DESC = "created_desc"
    CREATED_ASC = "created_asc"
    SIZE_DESC = "size_desc"
    SIZE_ASC = "size_asc"


class AdminMediaAssetListFilters(BaseModel):
    """Repository filters for admin media asset listing."""

    model_config = ConfigDict(frozen=True)

    media_asset_ids: tuple[MediaAssetId, ...] | None = None
    owner_user_id: UserId | None = None
    state: MediaAssetState | None = None
    reference_status: AdminMediaReferenceStatus | None = None
    created_before: datetime | None = None
    created_after: datetime | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    sort: AdminMediaAssetSort = AdminMediaAssetSort.CREATED_DESC


class AdminMediaAssetRecord(BaseModel):
    """Admin list projection for one media asset."""

    model_config = ConfigDict(frozen=True)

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
    orphan_cleanup_claimed_at: datetime | None


class AdminMediaAssetListPage(BaseModel):
    """Repository page for admin media assets."""

    model_config = ConfigDict(frozen=True)

    items: tuple[AdminMediaAssetRecord, ...]
    next_cursor: str | None


class AdminMediaClaimedAsset(BaseModel):
    """Asset claimed for admin deletion."""

    model_config = ConfigDict(frozen=True)

    media_asset_id: MediaAssetId
    owner_user_id: UserId
    storage_keys: tuple[MediaObjectKey, ...]


class OrphanCandidateRecord(BaseModel):
    """One orphan cleanup candidate's admission-relevant projection."""

    model_config = ConfigDict(frozen=True)

    media_asset_id: MediaAssetId
    owner_user_id: UserId
    unreferenced_since: datetime


class OrphanCandidatePage(BaseModel):
    """One page of orphan cleanup candidates, ordered by a stable asset id cursor."""

    model_config = ConfigDict(frozen=True)

    items: tuple[OrphanCandidateRecord, ...]
    next_cursor: MediaAssetId | None


@runtime_checkable
class MediaAssetCleanupRepositoryInterface(Protocol):
    """Repository operations for media asset deletion and cleanup lifecycles."""

    async def mark_unreferenced_assets(self, keys: Sequence[MediaObjectKey]) -> int:
        """Record the database time when persistent assets lose their last message link."""
        ...  # pragma: no cover

    async def get_db_now(self) -> datetime:
        """Read the database server clock used as the sole admission-time source of truth."""
        ...  # pragma: no cover

    async def resolve_asset_ids_by_storage_keys(self, keys: Sequence[MediaObjectKey]) -> list[MediaAssetId]:
        """Resolve the distinct media asset ids owning the given storage keys."""
        ...  # pragma: no cover

    async def page_orphan_candidates(
        self,
        *,
        cursor: MediaAssetId | None,
        limit: int,
    ) -> OrphanCandidatePage:
        """Read one stable-cursor page of PERSISTENT assets with a recorded unreferenced_since."""
        ...  # pragma: no cover

    async def claim_orphan_assets(
        self,
        media_asset_ids: Sequence[MediaAssetId],
        *,
        admission_now: datetime,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        """Atomically re-check and claim eligible orphan candidates for deletion.

        Re-validates PERSISTENT state, unreferenced_since presence, and message-link
        absence under a row lock before transitioning to DELETING with
        orphan_cleanup_claimed_at set to admission_now. Assets that no longer satisfy
        the condition (re-referenced, already claimed by another worker) are skipped.
        """
        ...  # pragma: no cover

    async def reclaim_stale_orphan_claims(
        self,
        *,
        stale_before: datetime,
        batch_size: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        """Reclaim orphan-cleanup-owned DELETING assets whose claim has gone stale.

        Only claims assets whose orphan_cleanup_claimed_at is set and <= stale_before,
        so DELETING rows owned by other cleanup paths are never taken.
        """
        ...  # pragma: no cover

    async def claim_expired_temporary_batch(
        self,
        cutoff: datetime,
        batch_size: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        """Atomically claim expired temporary assets for deletion.

        Transitions matching assets from temporary to deleting state via a single
        conditional UPDATE (state='temporary' AND expires_at <= cutoff LIMIT batch_size).
        Returns a list of (asset_id, storage_keys) tuples for claimed assets so that
        the caller can delete storage objects and then remove the DB rows.
        """
        ...  # pragma: no cover

    async def delete_claimed(self, asset_ids: list[MediaAssetId]) -> int:
        """Delete DB rows for assets that are already in deleting state.

        Returns the number of rows deleted.
        """
        ...  # pragma: no cover

    async def claim_owned_asset(
        self,
        owner_user_id: UserId,
        media_asset_id: MediaAssetId,
        *,
        temporary_only: bool,
    ) -> list[MediaObjectKey] | None:
        """Claim one unreferenced owned asset and return its storage keys."""
        ...  # pragma: no cover

    async def claim_user_cleanup_batch(
        self,
        owner_user_id: UserId,
        *,
        delete_orphaned: bool,
        delete_expired_temporary: bool,
        cutoff: datetime,
        limit: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        """Claim a batch of unreferenced or expired temporary assets owned by the user for deletion."""
        ...  # pragma: no cover

    async def list_admin_assets(self, filters: AdminMediaAssetListFilters) -> AdminMediaAssetListPage:
        """List media assets across owners for admin inspection."""
        ...  # pragma: no cover

    async def claim_admin_assets_for_delete(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        batch_limit: int,
    ) -> list[AdminMediaClaimedAsset]:
        """Claim selected unreferenced temporary/persistent assets for admin deletion."""
        ...  # pragma: no cover

    async def claim_admin_deleting_assets(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        batch_limit: int,
    ) -> list[AdminMediaClaimedAsset]:
        """Claim selected assets already in deleting state for retry."""
        ...  # pragma: no cover
