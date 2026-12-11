"""Owner-scoped asset metadata query used by message responses."""

from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.infrastructure.config.database_defaults import DATABASE_QUERY_CHUNK_SIZE
from filomesa.infrastructure.database.media_models import MediaAssetModel

# Bounded IN-list size so one response never builds an unbounded statement.
_QUERY_CHUNK_SIZE = DATABASE_QUERY_CHUNK_SIZE


async def load_part_metadata(
    session: AsyncSession,
    owner_user_id: UserId,
    media_asset_ids: Sequence[MediaAssetId],
) -> dict[MediaAssetId, MediaAssetPartMetadata]:
    """Return metadata for the unique, owner-matching assets; reads no variant or blob data."""
    unique_media_asset_ids: list[MediaAssetId] = list(dict.fromkeys(media_asset_ids))
    metadata: dict[MediaAssetId, MediaAssetPartMetadata] = {}
    for start in range(0, len(unique_media_asset_ids), _QUERY_CHUNK_SIZE):
        chunk = unique_media_asset_ids[start : start + _QUERY_CHUNK_SIZE]
        result = await session.execute(
            select(
                MediaAssetModel.id,
                MediaAssetModel.original_filename,
                MediaAssetModel.source_size_bytes,
            ).where(
                MediaAssetModel.owner_user_id == owner_user_id,
                cast(Any, MediaAssetModel.id).in_(chunk),
            )
        )
        for media_asset_id, original_filename, source_size_bytes in result.all():
            metadata[media_asset_id] = MediaAssetPartMetadata(
                filename=original_filename,
                original_size_bytes=source_size_bytes,
            )
    return metadata
