"""DB-driven orphan media asset cleanup SQL helpers."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import exists
from sqlmodel import select, update

from filomesa.domain.repositories.media_asset_cleanup_repository import (
    OrphanCandidatePage,
    OrphanCandidateRecord,
)
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)


async def mark_unreferenced_assets(session: AsyncSession, keys: Sequence[MediaObjectKey]) -> int:
    """Record orphaning for persistent assets whose final message link was deleted."""
    if not keys:
        return 0

    storage_keys = tuple(dict.fromkeys(key.to_wire_value() for key in keys))
    asset_ids_statement = (
        select(MediaVariantModel.media_asset_id)
        .where(cast(Any, MediaVariantModel.storage_key).in_(storage_keys))
        .distinct()
    )
    asset_ids_result = await session.execute(asset_ids_statement)
    asset_ids: tuple[MediaAssetId, ...] = tuple(asset_ids_result.scalars().all())
    if not asset_ids:
        return 0

    has_message_reference = exists().where(
        cast(Any, ChatMessageMediaAssetModel.media_asset_id) == cast(Any, MediaAssetModel.id)
    )
    result = await session.execute(
        update(MediaAssetModel)
        .where(
            cast(Any, MediaAssetModel.id).in_(asset_ids),
            cast(Any, MediaAssetModel.state) == MediaAssetState.PERSISTENT,
            cast(Any, MediaAssetModel.unreferenced_since).is_(None),
            ~has_message_reference,
        )
        .values(unreferenced_since=func.current_timestamp())
    )
    return int(cast(Any, result).rowcount)


async def get_db_now(session: AsyncSession) -> datetime:
    """Read the database server clock used as the sole admission-time source of truth."""
    return cast(datetime, (await session.execute(select(func.clock_timestamp()))).scalar_one())


async def resolve_asset_ids_by_storage_keys(
    session: AsyncSession, keys: Sequence[MediaObjectKey]
) -> list[MediaAssetId]:
    if not keys:
        return []
    storage_keys = tuple(dict.fromkeys(key.to_wire_value() for key in keys))
    statement = (
        select(MediaVariantModel.media_asset_id)
        .where(cast(Any, MediaVariantModel.storage_key).in_(storage_keys))
        .distinct()
    )
    result = await session.execute(statement)
    return list(result.scalars().all())


async def page_orphan_candidates(
    session: AsyncSession,
    *,
    cursor: MediaAssetId | None,
    limit: int,
) -> OrphanCandidatePage:
    conditions: list[Any] = [
        cast(Any, MediaAssetModel.state) == MediaAssetState.PERSISTENT,
        cast(Any, MediaAssetModel.unreferenced_since).is_not(None),
    ]
    if cursor is not None:
        conditions.append(cast(Any, MediaAssetModel.id) > cursor)
    statement = (
        select(MediaAssetModel.id, MediaAssetModel.owner_user_id, MediaAssetModel.unreferenced_since)
        .where(*conditions)
        .order_by(cast(Any, MediaAssetModel.id))
        .limit(limit)
    )
    result = await session.execute(statement)
    rows = result.all()
    items = tuple(
        OrphanCandidateRecord(media_asset_id=row[0], owner_user_id=row[1], unreferenced_since=row[2]) for row in rows
    )
    next_cursor = items[-1].media_asset_id if len(items) == limit else None
    return OrphanCandidatePage(items=items, next_cursor=next_cursor)


async def claim_orphan_assets(
    session: AsyncSession,
    media_asset_ids: Sequence[MediaAssetId],
    *,
    admission_now: datetime,
) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
    if not media_asset_ids:
        return []

    has_message_reference = exists().where(
        cast(Any, ChatMessageMediaAssetModel.media_asset_id) == cast(Any, MediaAssetModel.id)
    )
    select_stmt = (
        select(MediaAssetModel.id)
        .where(
            cast(Any, MediaAssetModel.id).in_(media_asset_ids),
            cast(Any, MediaAssetModel.state) == MediaAssetState.PERSISTENT,
            cast(Any, MediaAssetModel.unreferenced_since).is_not(None),
            ~has_message_reference,
        )
        .with_for_update(skip_locked=True)
    )
    result = await session.execute(select_stmt)
    claimable_ids: list[MediaAssetId] = list(result.scalars().all())
    if not claimable_ids:
        return []

    await session.execute(
        update(MediaAssetModel)
        .where(cast(Any, MediaAssetModel.id).in_(claimable_ids))
        .values(state=MediaAssetState.DELETING, orphan_cleanup_claimed_at=admission_now)
    )

    return await _load_claimed_variants(session, claimable_ids)


async def reclaim_stale_orphan_claims(
    session: AsyncSession,
    *,
    stale_before: datetime,
    batch_size: int,
) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
    select_stmt = (
        select(MediaAssetModel.id)
        .where(
            cast(Any, MediaAssetModel.state) == MediaAssetState.DELETING,
            cast(Any, MediaAssetModel.orphan_cleanup_claimed_at).is_not(None),
            cast(Any, MediaAssetModel.orphan_cleanup_claimed_at) <= stale_before,
        )
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    result = await session.execute(select_stmt)
    asset_ids: list[MediaAssetId] = list(result.scalars().all())
    if not asset_ids:
        return []

    reclaimed_at = await get_db_now(session)
    await session.execute(
        update(MediaAssetModel)
        .where(cast(Any, MediaAssetModel.id).in_(asset_ids))
        .values(orphan_cleanup_claimed_at=reclaimed_at)
    )

    return await _load_claimed_variants(session, asset_ids)


async def _load_claimed_variants(
    session: AsyncSession, asset_ids: list[MediaAssetId]
) -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
    variants_stmt = select(MediaVariantModel).where(cast(Any, MediaVariantModel.media_asset_id).in_(asset_ids))
    variants_res = await session.execute(variants_stmt)
    variants = list(variants_res.scalars().all())

    claimed_map: dict[MediaAssetId, list[MediaObjectKey]] = {aid: [] for aid in asset_ids}
    for v in variants:
        claimed_map[v.media_asset_id].append(MediaObjectKey.parse(v.storage_key))

    return list(claimed_map.items())
