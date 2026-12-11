"""In-memory media asset repository stub."""

from collections.abc import Sequence
from datetime import UTC, datetime

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaAssetListPage,
    AdminMediaAssetRecord,
    AdminMediaClaimedAsset,
    AdminMediaReferenceStatus,
    MediaAssetCleanupRepositoryInterface,
    OrphanCandidatePage,
    OrphanCandidateRecord,
)
from filomesa.domain.repositories.media_asset_repository import MediaAssetRepositoryInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata, MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class StubMediaAssetRepository(MediaAssetRepositoryInterface, MediaAssetCleanupRepositoryInterface):
    def __init__(self) -> None:
        self.assets: dict[MediaAssetId, MediaAsset] = {}
        self.marked_unreferenced_keys: list[tuple[MediaObjectKey, ...]] = []
        # Mirrors ChatMessageMediaAssetModel: asset ids referenced by a chat message,
        # used to replicate the "orphaned" (unreferenced) condition from
        # MediaAssetCleanupRepositoryImpl.claim_user_cleanup_batch.
        self.referenced_asset_ids: set[MediaAssetId] = set()
        # Mirrors MediaAssetModel.unreferenced_since / orphan_cleanup_claimed_at, which
        # are not part of the shared MediaAsset entity.
        self.unreferenced_since_by_id: dict[MediaAssetId, datetime] = {}
        self.orphan_cleanup_claimed_at_by_id: dict[MediaAssetId, datetime] = {}
        self.db_now: datetime = datetime.now(UTC)
        self.part_metadata_queries: list[tuple[MediaAssetId, ...]] = []

    async def mark_unreferenced_assets(self, keys: Sequence[MediaObjectKey]) -> int:
        """Record cleanup producer calls made by delete use-case tests."""
        self.marked_unreferenced_keys.append(tuple(keys))
        return 0

    async def get_db_now(self) -> datetime:
        return self.db_now

    async def resolve_asset_ids_by_storage_keys(self, keys: Sequence[MediaObjectKey]) -> list[MediaAssetId]:
        key_set = set(keys)
        resolved: list[MediaAssetId] = []
        for asset in self.assets.values():
            if any(variant.storage_key in key_set for variant in asset.variants) and asset.id not in resolved:
                resolved.append(asset.id)
        return resolved

    async def page_orphan_candidates(
        self,
        *,
        cursor: MediaAssetId | None,
        limit: int,
    ) -> OrphanCandidatePage:
        eligible = sorted(
            (
                asset
                for asset in self.assets.values()
                if asset.state == MediaAssetState.PERSISTENT and asset.id in self.unreferenced_since_by_id
            ),
            key=lambda asset: str(asset.id),
        )
        if cursor is not None:
            eligible = [asset for asset in eligible if str(asset.id) > str(cursor)]
        page = eligible[:limit]
        next_cursor = page[-1].id if len(page) == limit else None
        items = tuple(
            OrphanCandidateRecord(
                media_asset_id=asset.id,
                owner_user_id=asset.owner_user_id,
                unreferenced_since=self.unreferenced_since_by_id[asset.id],
            )
            for asset in page
        )
        return OrphanCandidatePage(items=items, next_cursor=next_cursor)

    async def claim_orphan_assets(
        self,
        media_asset_ids: Sequence[MediaAssetId],
        *,
        admission_now: datetime,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]] = []
        for asset_id in media_asset_ids:
            asset = self.assets.get(asset_id)
            if asset is None:
                continue
            if asset.state != MediaAssetState.PERSISTENT:
                continue
            if asset_id not in self.unreferenced_since_by_id:
                continue
            if asset_id in self.referenced_asset_ids:
                continue
            asset.claim_deletion()
            self.orphan_cleanup_claimed_at_by_id[asset_id] = admission_now
            claimed.append((asset_id, [variant.storage_key for variant in asset.variants]))
        return claimed

    async def reclaim_stale_orphan_claims(
        self,
        *,
        stale_before: datetime,
        batch_size: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]] = []
        for asset_id, claimed_at in list(self.orphan_cleanup_claimed_at_by_id.items()):
            if len(claimed) >= batch_size:
                break
            asset = self.assets.get(asset_id)
            if asset is None or asset.state != MediaAssetState.DELETING:
                continue
            if claimed_at > stale_before:
                continue
            self.orphan_cleanup_claimed_at_by_id[asset_id] = self.db_now
            claimed.append((asset_id, [variant.storage_key for variant in asset.variants]))
        return claimed

    async def create(self, asset: MediaAsset) -> MediaAsset:
        self.assets[asset.id] = asset
        return asset

    async def get_by_id(self, owner_user_id: UserId, media_asset_id: MediaAssetId) -> MediaAsset | None:
        asset = self.assets.get(media_asset_id)
        return asset if asset is not None and asset.owner_user_id == owner_user_id else None

    async def get_by_id_for_update(self, owner_user_id: UserId, media_asset_id: MediaAssetId) -> MediaAsset | None:
        return await self.get_by_id(owner_user_id, media_asset_id)

    async def get_part_metadata_by_ids(
        self,
        owner_user_id: UserId,
        media_asset_ids: Sequence[MediaAssetId],
    ) -> dict[MediaAssetId, MediaAssetPartMetadata]:
        self.part_metadata_queries.append(tuple(media_asset_ids))
        return {
            asset.id: MediaAssetPartMetadata(
                filename=asset.original_filename,
                original_size_bytes=asset.source_size_bytes,
            )
            for asset in self.assets.values()
            if asset.id in media_asset_ids and asset.owner_user_id == owner_user_id
        }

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
        assets = [
            asset
            for asset in self.assets.values()
            if asset.owner_user_id == owner_user_id
            and asset.state in (MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT)
        ]
        if status == "temporary":
            assets = [a for a in assets if a.state == MediaAssetState.TEMPORARY]
        elif status == "unreferenced":
            assets = [a for a in assets if a.state == MediaAssetState.PERSISTENT]
        elif status == "in_use":
            assets = []
        if purpose is not None:
            assets = [asset for asset in assets if asset.purpose.value == purpose]
        if sort == "created_asc":
            assets.sort(key=lambda asset: (asset.created_at, str(asset.id)))
        elif sort == "name_asc":
            assets.sort(key=lambda asset: (asset.original_filename or "", str(asset.id)))
        elif sort == "size_desc":
            assets.sort(key=lambda asset: (-(asset.source_size_bytes or 0), str(asset.id)))
        else:
            assets.sort(key=lambda asset: (asset.created_at, str(asset.id)), reverse=True)
        return [(asset, 0, False) for asset in assets[offset : offset + limit]]

    async def get_summary_by_owner(
        self,
        owner_user_id: UserId,
        *,
        status: str | None = None,
        purpose: str | None = None,
    ) -> dict[str, int]:
        assets = [
            asset
            for asset in self.assets.values()
            if asset.owner_user_id == owner_user_id
            and asset.state in (MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT)
        ]
        if status == "temporary":
            assets = [a for a in assets if a.state == MediaAssetState.TEMPORARY]
        elif status == "unreferenced":
            assets = [a for a in assets if a.state == MediaAssetState.PERSISTENT]
        elif status == "in_use":
            assets = []
        if purpose is not None:
            assets = [asset for asset in assets if asset.purpose.value == purpose]

        total_source_size_bytes = sum(a.source_size_bytes or 0 for a in assets)
        total_original_variant_size = 0
        total_stored_size_bytes = 0
        total_variants_count = 0
        temporary_count = 0
        in_use_count = 0
        unreferenced_count = 0

        for a in assets:
            if a.state == MediaAssetState.TEMPORARY:
                temporary_count += 1
            else:
                unreferenced_count += 1
            for v in a.variants:
                total_stored_size_bytes += v.size_bytes
                total_variants_count += 1
                if v.kind.value == "original":
                    total_original_variant_size += v.size_bytes

        return {
            "total_source_size_bytes": total_source_size_bytes,
            "total_original_variant_size_bytes": total_original_variant_size,
            "total_stored_size_bytes": total_stored_size_bytes,
            "total_variants_count": total_variants_count,
            "temporary_count": temporary_count,
            "in_use_count": in_use_count,
            "unreferenced_count": unreferenced_count,
            "vision_count": sum(a.purpose is MediaPurpose.VISION for a in assets),
            "audio_count": sum(a.purpose is MediaPurpose.AUDIO for a in assets),
            "document_count": sum(a.purpose is MediaPurpose.DOCUMENT for a in assets),
        }

    async def find_existing_storage_keys(self, keys: list[MediaObjectKey]) -> set[MediaObjectKey]:
        existing: set[MediaObjectKey] = set()
        for asset in self.assets.values():
            for variant in asset.variants:
                if variant.storage_key in keys:
                    existing.add(variant.storage_key)
        return existing

    async def claim_expired_temporary_batch(
        self,
        cutoff: datetime,
        batch_size: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]] = []
        for asset in self.assets.values():
            if asset.state == MediaAssetState.TEMPORARY and asset.expires_at is not None and asset.expires_at <= cutoff:
                asset.claim_deletion()
                claimed.append((asset.id, [v.storage_key for v in asset.variants]))
                if len(claimed) >= batch_size:
                    break
        return claimed

    async def delete_claimed(self, asset_ids: list[MediaAssetId]) -> int:
        deleted_count = 0
        for asset_id in asset_ids:
            if asset_id in self.assets:
                asset = self.assets[asset_id]
                if asset.state == MediaAssetState.DELETING:
                    del self.assets[asset_id]
                    deleted_count += 1
        return deleted_count

    async def claim_owned_asset(
        self,
        owner_user_id: UserId,
        media_asset_id: MediaAssetId,
        *,
        temporary_only: bool,
    ) -> list[MediaObjectKey] | None:
        asset = await self.get_by_id(owner_user_id, media_asset_id)
        if asset is None or (temporary_only and asset.state is not MediaAssetState.TEMPORARY):
            return None
        asset.claim_deletion()
        return [variant.storage_key for variant in asset.variants]

    async def claim_user_cleanup_batch(
        self,
        owner_user_id: UserId,
        *,
        delete_orphaned: bool,
        delete_expired_temporary: bool,
        cutoff: datetime,
        limit: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]] = []
        for asset in list(self.assets.values()):
            if asset.owner_user_id != owner_user_id:
                continue
            should_claim = False
            if delete_expired_temporary and asset.state == MediaAssetState.TEMPORARY:
                if asset.expires_at is not None and asset.expires_at <= cutoff:
                    should_claim = True
            if (
                delete_orphaned
                and asset.state == MediaAssetState.PERSISTENT
                and asset.id not in self.referenced_asset_ids
            ):
                should_claim = True

            if should_claim:
                asset.claim_deletion()
                claimed.append((asset.id, [v.storage_key for v in asset.variants]))
                if len(claimed) >= limit:
                    break
        return claimed

    async def list_admin_assets(self, filters: AdminMediaAssetListFilters) -> AdminMediaAssetListPage:
        assets = list(self.assets.values())
        if filters.media_asset_ids is not None:
            selected_ids: set[MediaAssetId] = set(filters.media_asset_ids)
            assets = [asset for asset in assets if asset.id in selected_ids]
        if filters.owner_user_id is not None:
            assets = [asset for asset in assets if asset.owner_user_id == filters.owner_user_id]
        if filters.state is not None:
            assets = [asset for asset in assets if asset.state == filters.state]
        if filters.reference_status is AdminMediaReferenceStatus.IN_USE:
            assets = [asset for asset in assets if asset.id in self.referenced_asset_ids]
        elif filters.reference_status is AdminMediaReferenceStatus.UNREFERENCED:
            assets = [asset for asset in assets if asset.id not in self.referenced_asset_ids]
        if filters.created_before is not None:
            assets = [asset for asset in assets if asset.created_at <= filters.created_before]
        if filters.created_after is not None:
            assets = [asset for asset in assets if asset.created_at >= filters.created_after]
        assets.sort(key=lambda asset: (asset.created_at, str(asset.id)), reverse=True)
        offset = filters.offset
        page_items = assets[offset : offset + filters.limit]
        next_cursor = str(offset + filters.limit) if len(assets) > offset + filters.limit else None
        return AdminMediaAssetListPage(
            items=tuple(self._to_admin_record(asset) for asset in page_items),
            next_cursor=next_cursor,
        )

    async def claim_admin_assets_for_delete(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        batch_limit: int,
    ) -> list[AdminMediaClaimedAsset]:
        claimed: list[AdminMediaClaimedAsset] = []
        for asset_id in media_asset_ids:
            asset = self.assets.get(asset_id)
            if asset is None:
                continue
            if asset.state not in {MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT}:
                continue
            if asset.id in self.referenced_asset_ids:
                continue
            asset.claim_deletion()
            claimed.append(
                AdminMediaClaimedAsset(
                    media_asset_id=asset.id,
                    owner_user_id=asset.owner_user_id,
                    storage_keys=tuple(variant.storage_key for variant in asset.variants),
                )
            )
            if len(claimed) >= batch_limit:
                break
        return claimed

    async def claim_admin_deleting_assets(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        batch_limit: int,
    ) -> list[AdminMediaClaimedAsset]:
        claimed: list[AdminMediaClaimedAsset] = []
        for asset_id in media_asset_ids:
            asset = self.assets.get(asset_id)
            if asset is None or asset.state is not MediaAssetState.DELETING:
                continue
            claimed.append(
                AdminMediaClaimedAsset(
                    media_asset_id=asset.id,
                    owner_user_id=asset.owner_user_id,
                    storage_keys=tuple(variant.storage_key for variant in asset.variants),
                )
            )
            if len(claimed) >= batch_limit:
                break
        return claimed

    def _to_admin_record(self, asset: MediaAsset) -> AdminMediaAssetRecord:
        referenced_count = 1 if asset.id in self.referenced_asset_ids else 0
        return AdminMediaAssetRecord(
            media_asset_id=asset.id,
            owner_user_id=asset.owner_user_id,
            state=asset.state,
            purpose=asset.purpose,
            reference_status=(
                AdminMediaReferenceStatus.IN_USE if referenced_count > 0 else AdminMediaReferenceStatus.UNREFERENCED
            ),
            original_filename=asset.original_filename,
            source_size_bytes=asset.source_size_bytes,
            stored_size_bytes=sum(variant.size_bytes for variant in asset.variants),
            variants_count=len(asset.variants),
            referenced_session_count=referenced_count,
            created_at=asset.created_at,
            expires_at=asset.expires_at,
            unreferenced_since=self.unreferenced_since_by_id.get(asset.id),
            orphan_cleanup_claimed_at=self.orphan_cleanup_claimed_at_by_id.get(asset.id),
        )
