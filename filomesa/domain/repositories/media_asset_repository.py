"""Media asset aggregate repository contract."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


@runtime_checkable
class MediaAssetRepositoryInterface(Protocol):
    async def get_by_id(self, owner_user_id: UserId, media_asset_id: MediaAssetId) -> MediaAsset | None:
        """Return an owner-scoped media asset aggregate."""
        ...  # pragma: no cover

    async def get_part_metadata_by_ids(
        self,
        owner_user_id: UserId,
        media_asset_ids: Sequence[MediaAssetId],
    ) -> dict[MediaAssetId, MediaAssetPartMetadata]:
        """Return owner-scoped part metadata for the unique requested assets.

        Assets that do not exist or belong to another owner are absent from the result.
        Reads no variant or blob data.
        """
        ...  # pragma: no cover


@runtime_checkable
class MediaAssetCommandRepositoryInterface(Protocol):
    async def create(self, asset: MediaAsset) -> MediaAsset:
        """Persist one complete media asset aggregate."""
        ...  # pragma: no cover


@runtime_checkable
class MediaAssetLockRepositoryInterface(Protocol):
    async def get_by_id_for_update(self, owner_user_id: UserId, media_asset_id: MediaAssetId) -> MediaAsset | None:
        """Return and lock an owner-scoped media asset aggregate."""
        ...  # pragma: no cover


@runtime_checkable
class MediaAssetListRepositoryInterface(Protocol):
    async def list_by_owner(
        self,
        owner_user_id: UserId,
        *,
        status: str | None = None,
        purpose: str | None = None,
        sort: str = "created_desc",
        limit: int,
        offset: int,
    ) -> list[tuple[MediaAsset, int, bool]]:
        """Return owner assets with session count and reference state."""
        ...  # pragma: no cover

    async def get_summary_by_owner(
        self,
        owner_user_id: UserId,
        *,
        status: str | None = None,
        purpose: str | None = None,
    ) -> dict[str, int]:
        """Return aggregated media statistics for the owner."""
        ...  # pragma: no cover

    async def find_existing_storage_keys(self, keys: list[MediaObjectKey]) -> set[MediaObjectKey]:
        """Return subset of keys that exist in DB variants."""
        ...  # pragma: no cover
