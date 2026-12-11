"""Single-query media inventory summary aggregation."""

from typing import Any, cast

from sqlalchemy import case, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose, MediaVariantKind
from filomesa.infrastructure.database.media_models import MediaAssetModel, MediaVariantModel

SUMMARY_KEYS = (
    "total_source_size_bytes",
    "total_original_variant_size_bytes",
    "total_stored_size_bytes",
    "total_variants_count",
    "temporary_count",
    "in_use_count",
    "unreferenced_count",
    "vision_count",
    "audio_count",
    "document_count",
)


async def aggregate_media_summary(
    session: AsyncSession,
    *,
    where_clauses: list[Any],
    referenced: Any,
) -> dict[str, int]:
    """Aggregate asset and variant totals without multiplying asset rows."""
    stored_size = (
        select(func.coalesce(func.sum(MediaVariantModel.size_bytes), 0))
        .where(MediaVariantModel.media_asset_id == MediaAssetModel.id)
        .scalar_subquery()
    )
    original_size = (
        select(func.coalesce(func.sum(MediaVariantModel.size_bytes), 0))
        .where(
            MediaVariantModel.media_asset_id == MediaAssetModel.id,
            MediaVariantModel.kind == MediaVariantKind.ORIGINAL,
        )
        .scalar_subquery()
    )
    variant_count = (
        select(func.count())
        .select_from(MediaVariantModel)
        .where(MediaVariantModel.media_asset_id == MediaAssetModel.id)
        .scalar_subquery()
    )
    sql_select = cast(Any, select)
    asset_stats: Any = (
        sql_select(
            cast(Any, MediaAssetModel.state).label("state"),
            cast(Any, MediaAssetModel.purpose).label("purpose"),
            func.coalesce(MediaAssetModel.source_size_bytes, 0).label("source_size"),
            stored_size.label("stored_size"),
            original_size.label("original_size"),
            variant_count.label("variant_count"),
            referenced.label("referenced"),
        )
        .where(*where_clauses)
        .subquery()
    )
    statement: Any = sql_select(
        func.coalesce(func.sum(asset_stats.c.source_size), 0),
        func.coalesce(func.sum(asset_stats.c.original_size), 0),
        func.coalesce(func.sum(asset_stats.c.stored_size), 0),
        func.coalesce(func.sum(asset_stats.c.variant_count), 0),
        func.coalesce(func.sum(case((asset_stats.c.state == MediaAssetState.TEMPORARY, 1), else_=0)), 0),
        func.coalesce(
            func.sum(
                case(
                    (
                        (asset_stats.c.state == MediaAssetState.PERSISTENT) & asset_stats.c.referenced,
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (
                        (asset_stats.c.state == MediaAssetState.PERSISTENT) & ~asset_stats.c.referenced,
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(func.sum(case((asset_stats.c.purpose == MediaPurpose.VISION, 1), else_=0)), 0),
        func.coalesce(func.sum(case((asset_stats.c.purpose == MediaPurpose.AUDIO, 1), else_=0)), 0),
        func.coalesce(func.sum(case((asset_stats.c.purpose == MediaPurpose.DOCUMENT, 1), else_=0)), 0),
    )
    result = await session.execute(statement)
    row: tuple[Any, ...] = tuple(result.one())
    return dict(zip(SUMMARY_KEYS, (int(value) for value in row), strict=True))
