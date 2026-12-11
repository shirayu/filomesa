"""SQLAlchemy implementation of media asset cleanup repository."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import exists
from sqlmodel import select, update

from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaAssetListPage,
    AdminMediaClaimedAsset,
    MediaAssetCleanupRepositoryInterface,
    OrphanCandidatePage,
)
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.repositories.admin_media_cleanup import (
    claim_admin_assets,
    list_admin_assets,
)
from filomesa.infrastructure.database.repositories.orphan_media_cleanup import (
    claim_orphan_assets,
    get_db_now,
    mark_unreferenced_assets,
    page_orphan_candidates,
    reclaim_stale_orphan_claims,
    resolve_asset_ids_by_storage_keys,
)


class MediaAssetCleanupRepositoryImpl(
    MediaAssetCleanupRepositoryInterface,
):
    """SQLAlchemy repository implementation for media asset cleanups."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def mark_unreferenced_assets(self, keys: Sequence[MediaObjectKey]) -> int:
        """Record orphaning for persistent assets whose final message link was deleted."""
        return await mark_unreferenced_assets(self._session, keys)

    async def get_db_now(self) -> datetime:
        """Read the database server clock used as the sole admission-time source of truth."""
        return await get_db_now(self._session)

    async def resolve_asset_ids_by_storage_keys(self, keys: Sequence[MediaObjectKey]) -> list[MediaAssetId]:
        return await resolve_asset_ids_by_storage_keys(self._session, keys)

    async def page_orphan_candidates(
        self,
        *,
        cursor: MediaAssetId | None,
        limit: int,
    ) -> OrphanCandidatePage:
        return await page_orphan_candidates(self._session, cursor=cursor, limit=limit)

    async def claim_orphan_assets(
        self,
        media_asset_ids: Sequence[MediaAssetId],
        *,
        admission_now: datetime,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        return await claim_orphan_assets(self._session, media_asset_ids, admission_now=admission_now)

    async def reclaim_stale_orphan_claims(
        self,
        *,
        stale_before: datetime,
        batch_size: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        return await reclaim_stale_orphan_claims(self._session, stale_before=stale_before, batch_size=batch_size)

    async def list_admin_assets(self, filters: AdminMediaAssetListFilters) -> AdminMediaAssetListPage:
        return await list_admin_assets(self._session, filters)

    async def claim_expired_temporary_batch(
        self,
        cutoff: datetime,
        batch_size: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        statement = (
            select(MediaAssetModel.id)
            .where(
                MediaAssetModel.state == MediaAssetState.TEMPORARY,
                cast(Any, MediaAssetModel.expires_at) <= cutoff,
            )
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.execute(statement)
        asset_ids: list[MediaAssetId] = list(result.scalars().all())

        if not asset_ids:
            return []

        await self._session.execute(
            update(MediaAssetModel)
            .where(cast(Any, MediaAssetModel.id).in_(asset_ids))
            .values(state=MediaAssetState.DELETING, expires_at=None)
        )

        variants_stmt = select(MediaVariantModel).where(cast(Any, MediaVariantModel.media_asset_id).in_(asset_ids))
        variants_res = await self._session.execute(variants_stmt)
        variants = list(variants_res.scalars().all())

        claimed_map: dict[MediaAssetId, list[MediaObjectKey]] = {aid: [] for aid in asset_ids}
        for v in variants:
            claimed_map[v.media_asset_id].append(MediaObjectKey.parse(v.storage_key))

        return list(claimed_map.items())

    async def delete_claimed(self, asset_ids: list[MediaAssetId]) -> int:
        if not asset_ids:
            return 0

        # We first query to ensure we only delete DELETING assets
        stmt = select(MediaAssetModel.id).where(
            cast(Any, MediaAssetModel.id).in_(asset_ids),
            MediaAssetModel.state == MediaAssetState.DELETING,
        )
        res = await self._session.execute(stmt)
        to_delete = list(res.scalars().all())

        if not to_delete:
            return 0

        # Delete from variants first
        from sqlmodel import delete

        await self._session.execute(
            delete(MediaVariantModel).where(cast(Any, MediaVariantModel.media_asset_id).in_(to_delete))
        )
        await self._session.execute(delete(MediaAssetModel).where(cast(Any, MediaAssetModel.id).in_(to_delete)))

        return len(to_delete)

    async def claim_owned_asset(
        self,
        owner_user_id: UserId,
        media_asset_id: MediaAssetId,
        *,
        temporary_only: bool,
    ) -> list[MediaObjectKey] | None:
        where_clauses = [
            MediaAssetModel.id == media_asset_id,
            MediaAssetModel.owner_user_id == owner_user_id,
            cast(Any, MediaAssetModel.state).in_([MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT]),
        ]
        if temporary_only:
            where_clauses.append(MediaAssetModel.state == MediaAssetState.TEMPORARY)

        stmt = select(MediaAssetModel).where(*where_clauses).with_for_update()
        res = await self._session.execute(stmt)
        asset = res.scalar_one_or_none()
        if asset is None:
            return None

        # Transition state to DELETING
        asset.state = MediaAssetState.DELETING
        asset.expires_at = None
        self._session.add(asset)
        await self._session.flush()

        variants_stmt = select(MediaVariantModel).where(MediaVariantModel.media_asset_id == media_asset_id)
        variants_res = await self._session.execute(variants_stmt)
        return [MediaObjectKey.parse(v.storage_key) for v in variants_res.scalars().all()]

    async def claim_user_cleanup_batch(
        self,
        owner_user_id: UserId,
        *,
        delete_orphaned: bool,
        delete_expired_temporary: bool,
        cutoff: datetime,
        limit: int,
    ) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
        from sqlalchemy import and_, or_

        conditions: list[Any] = []
        if delete_expired_temporary:
            conditions.append(
                and_(
                    cast(Any, MediaAssetModel.state == MediaAssetState.TEMPORARY),
                    cast(Any, MediaAssetModel.expires_at) <= cutoff,
                )
            )
        if delete_orphaned:
            conditions.append(
                and_(
                    cast(Any, MediaAssetModel.state == MediaAssetState.PERSISTENT),
                    cast(
                        Any, ~exists().where(cast(Any, ChatMessageMediaAssetModel.media_asset_id == MediaAssetModel.id))
                    ),
                )
            )

        if not conditions:
            return []

        select_stmt = (
            select(MediaAssetModel.id)
            .where(
                cast(Any, MediaAssetModel.owner_user_id == owner_user_id),
                cast(Any, or_(*conditions)),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.execute(select_stmt)
        asset_ids: list[MediaAssetId] = list(result.scalars().all())

        if not asset_ids:
            return []

        await self._session.execute(
            update(MediaAssetModel)
            .where(cast(Any, MediaAssetModel.id).in_(asset_ids))
            .values(state=MediaAssetState.DELETING, expires_at=None)
        )

        variants_stmt = select(MediaVariantModel).where(cast(Any, MediaVariantModel.media_asset_id).in_(asset_ids))
        variants_res = await self._session.execute(variants_stmt)
        variants = list(variants_res.scalars().all())

        claimed_map: dict[MediaAssetId, list[MediaObjectKey]] = {aid: [] for aid in asset_ids}
        for v in variants:
            claimed_map[v.media_asset_id].append(MediaObjectKey.parse(v.storage_key))

        return list(claimed_map.items())

    async def claim_admin_assets_for_delete(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        batch_limit: int,
    ) -> list[AdminMediaClaimedAsset]:
        if not media_asset_ids:
            return []
        return await self._claim_admin_assets(
            media_asset_ids,
            states=[MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT],
            batch_limit=batch_limit,
            require_unreferenced=True,
        )

    async def claim_admin_deleting_assets(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        batch_limit: int,
    ) -> list[AdminMediaClaimedAsset]:
        if not media_asset_ids:
            return []
        return await self._claim_admin_assets(
            media_asset_ids,
            states=[MediaAssetState.DELETING],
            batch_limit=batch_limit,
            require_unreferenced=False,
        )

    async def _claim_admin_assets(
        self,
        media_asset_ids: list[MediaAssetId],
        *,
        states: list[MediaAssetState],
        batch_limit: int,
        require_unreferenced: bool,
    ) -> list[AdminMediaClaimedAsset]:
        return await claim_admin_assets(
            self._session,
            media_asset_ids,
            states=states,
            batch_limit=batch_limit,
            require_unreferenced=require_unreferenced,
        )
