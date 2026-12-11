"""Admin media cleanup SQL helpers."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import exists
from sqlmodel import select, update

from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaAssetListPage,
    AdminMediaAssetRecord,
    AdminMediaAssetSort,
    AdminMediaClaimedAsset,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)


async def list_admin_assets(session: AsyncSession, filters: AdminMediaAssetListFilters) -> AdminMediaAssetListPage:
    offset = filters.offset
    variant_asset_column = cast(Any, MediaVariantModel.media_asset_id)
    variant_storage_key = cast(Any, MediaVariantModel.storage_key)
    variant_size_bytes = cast(Any, MediaVariantModel.size_bytes)
    reference_asset_column = cast(Any, ChatMessageMediaAssetModel.media_asset_id)
    reference_message_column = cast(Any, ChatMessageMediaAssetModel.chat_message_id)
    variant_agg = (
        select(
            variant_asset_column.label("media_asset_id"),
            func.count(variant_storage_key).label("variants_count"),
            func.coalesce(func.sum(variant_size_bytes), 0).label("stored_size_bytes"),
        )
        .group_by(variant_asset_column)
        .subquery()
    )
    ref_agg = (
        select(
            reference_asset_column.label("media_asset_id"),
            func.count(reference_message_column).label("referenced_session_count"),
        )
        .group_by(reference_asset_column)
        .subquery()
    )
    ref_count = func.coalesce(ref_agg.c.referenced_session_count, 0)
    stored_size = func.coalesce(variant_agg.c.stored_size_bytes, 0)
    select_any = cast(Any, select)
    stmt: Any = (
        select_any(
            cast(Any, MediaAssetModel.id).label("id"),
            cast(Any, MediaAssetModel.owner_user_id).label("owner_user_id"),
            cast(Any, MediaAssetModel.state).label("state"),
            cast(Any, MediaAssetModel.purpose).label("purpose"),
            cast(Any, MediaAssetModel.original_filename).label("original_filename"),
            cast(Any, MediaAssetModel.source_size_bytes).label("source_size_bytes"),
            cast(Any, MediaAssetModel.created_at).label("created_at"),
            cast(Any, MediaAssetModel.expires_at).label("expires_at"),
            cast(Any, MediaAssetModel.unreferenced_since).label("unreferenced_since"),
            cast(Any, MediaAssetModel.orphan_cleanup_claimed_at).label("orphan_cleanup_claimed_at"),
            stored_size.label("stored_size_bytes"),
            func.coalesce(variant_agg.c.variants_count, 0).label("variants_count"),
            ref_count.label("referenced_session_count"),
        )
        .outerjoin(variant_agg, variant_agg.c.media_asset_id == cast(Any, MediaAssetModel.id))
        .outerjoin(ref_agg, ref_agg.c.media_asset_id == cast(Any, MediaAssetModel.id))
        .where(*_admin_asset_where(filters))
        .where(*_admin_asset_reference_where(filters, ref_count))
        .order_by(*_admin_asset_order(filters.sort, stored_size))
        .offset(offset)
        .limit(filters.limit + 1)
    )
    result: Any = await session.execute(stmt)
    rows: list[Any] = list(result.all())
    next_cursor = _encode_cursor(offset + filters.limit) if len(rows) > filters.limit else None
    rows = rows[: filters.limit]
    return AdminMediaAssetListPage(items=tuple(_row_to_admin_asset(row) for row in rows), next_cursor=next_cursor)


async def claim_admin_assets(
    session: AsyncSession,
    media_asset_ids: list[MediaAssetId],
    *,
    states: list[MediaAssetState],
    batch_limit: int,
    require_unreferenced: bool,
) -> list[AdminMediaClaimedAsset]:
    where_clauses: list[Any] = [
        cast(Any, MediaAssetModel.id).in_(media_asset_ids),
        cast(Any, MediaAssetModel.state).in_(states),
    ]
    if require_unreferenced:
        where_clauses.append(
            cast(Any, ~exists().where(cast(Any, ChatMessageMediaAssetModel.media_asset_id == MediaAssetModel.id)))
        )

    stmt = (
        select(MediaAssetModel.id, MediaAssetModel.owner_user_id)
        .where(*where_clauses)
        .limit(batch_limit)
        .with_for_update(skip_locked=True)
    )
    result = await session.execute(stmt)
    claimed_rows = list(result.all())
    claimed_media_asset_ids: list[MediaAssetId] = [row.id for row in claimed_rows]
    if not claimed_media_asset_ids:
        return []

    if states != [MediaAssetState.DELETING]:
        await session.execute(
            update(MediaAssetModel)
            .where(cast(Any, MediaAssetModel.id).in_(claimed_media_asset_ids))
            .values(state=MediaAssetState.DELETING, expires_at=None)
        )

    variants_stmt = select(MediaVariantModel).where(
        cast(Any, MediaVariantModel.media_asset_id).in_(claimed_media_asset_ids)
    )
    variants_res = await session.execute(variants_stmt)
    storage_keys: dict[MediaAssetId, list[MediaObjectKey]] = {asset_id: [] for asset_id in claimed_media_asset_ids}
    for variant in variants_res.scalars().all():
        storage_keys[variant.media_asset_id].append(MediaObjectKey.parse(variant.storage_key))

    owner_by_asset = {row.id: row.owner_user_id for row in claimed_rows}
    return [
        AdminMediaClaimedAsset(
            media_asset_id=asset_id,
            owner_user_id=owner_by_asset[asset_id],
            storage_keys=tuple(storage_keys[asset_id]),
        )
        for asset_id in claimed_media_asset_ids
    ]


def _admin_asset_where(filters: AdminMediaAssetListFilters) -> list[Any]:
    clauses: list[Any] = []
    if filters.media_asset_ids is not None:
        clauses.append(cast(Any, MediaAssetModel.id).in_(filters.media_asset_ids))
    if filters.owner_user_id is not None:
        clauses.append(MediaAssetModel.owner_user_id == filters.owner_user_id)
    if filters.state is not None:
        clauses.append(MediaAssetModel.state == filters.state)
    if filters.created_before is not None:
        clauses.append(cast(Any, MediaAssetModel.created_at) <= filters.created_before)
    if filters.created_after is not None:
        clauses.append(cast(Any, MediaAssetModel.created_at) >= filters.created_after)
    return clauses


def _admin_asset_reference_where(filters: AdminMediaAssetListFilters, ref_count: Any) -> list[Any]:
    if filters.reference_status is AdminMediaReferenceStatus.IN_USE:
        return [ref_count > 0]
    if filters.reference_status is AdminMediaReferenceStatus.UNREFERENCED:
        return [ref_count == 0]
    return []


def _admin_asset_order(sort: AdminMediaAssetSort, stored_size: Any) -> list[Any]:
    if sort is AdminMediaAssetSort.CREATED_ASC:
        return [cast(Any, MediaAssetModel.created_at).asc(), cast(Any, MediaAssetModel.id).asc()]
    if sort is AdminMediaAssetSort.SIZE_DESC:
        return [stored_size.desc(), cast(Any, MediaAssetModel.id).asc()]
    if sort is AdminMediaAssetSort.SIZE_ASC:
        return [stored_size.asc(), cast(Any, MediaAssetModel.id).asc()]
    return [cast(Any, MediaAssetModel.created_at).desc(), cast(Any, MediaAssetModel.id).asc()]


def _row_to_admin_asset(row: Any) -> AdminMediaAssetRecord:
    referenced_count = int(row.referenced_session_count or 0)
    return AdminMediaAssetRecord(
        media_asset_id=row.id,
        owner_user_id=row.owner_user_id,
        state=row.state,
        purpose=row.purpose,
        reference_status=(
            AdminMediaReferenceStatus.IN_USE if referenced_count > 0 else AdminMediaReferenceStatus.UNREFERENCED
        ),
        original_filename=row.original_filename,
        source_size_bytes=row.source_size_bytes,
        stored_size_bytes=int(row.stored_size_bytes or 0),
        variants_count=int(row.variants_count or 0),
        referenced_session_count=referenced_count,
        created_at=row.created_at,
        expires_at=row.expires_at,
        unreferenced_since=row.unreferenced_since,
        orphan_cleanup_claimed_at=row.orphan_cleanup_claimed_at,
    )


def _encode_cursor(offset: int) -> str:
    return f"offset:{offset}"
