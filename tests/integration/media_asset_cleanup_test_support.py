"""Shared asset-insertion helper for media asset cleanup repository tests."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.infrastructure.database.media_models import (
    MediaAssetModel,
    MediaVariantModel,
)


async def insert_media_asset(
    db_session: AsyncSession,
    *,
    user_id: UserId,
    purpose: MediaPurpose,
    filename: str,
    source_size: int,
    created_at: datetime,
    variant_sizes: tuple[int, ...],
    state: MediaAssetState = MediaAssetState.PERSISTENT,
    expires_at: datetime | None = None,
) -> MediaAssetId:
    media_asset_id = uuid.uuid4()
    db_session.add(
        MediaAssetModel(
            id=media_asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=purpose,
            processing_source=MediaProcessingSource.RAW,
            state=state,
            original_filename=filename,
            source_size_bytes=source_size,
            created_at=created_at,
            expires_at=expires_at,
        )
    )
    kinds = (MediaVariantKind.ORIGINAL, MediaVariantKind.RESIZED, MediaVariantKind.THUMBNAIL)
    for kind, size in zip(kinds, variant_sizes, strict=False):
        db_session.add(
            MediaVariantModel(
                media_asset_id=media_asset_id,
                purpose=purpose,
                kind=kind,
                storage_key=f"media/{user_id}/{media_asset_id}/{kind.value}",
                content_type="image/avif" if purpose is MediaPurpose.VISION else "application/pdf",
                size_bytes=size,
                image_properties={"width": 100, "height": 100} if purpose is MediaPurpose.VISION else None,
            )
        )
    await db_session.flush()
    return media_asset_id
