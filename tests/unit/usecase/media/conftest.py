"""Shared helpers for media usecase tests."""

from filomesa.domain.entities.media_asset import MediaVariant
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaPurpose, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


def image_variant(
    user_id: UserId, asset_id: MediaAssetId, kind: MediaVariantKind = MediaVariantKind.ORIGINAL
) -> MediaVariant:
    return MediaVariant(
        purpose=MediaPurpose.VISION,
        kind=kind,
        storage_key=MediaObjectKey.parse(f"media/{user_id}/{asset_id}/{kind.value}.avif"),
        content_type="image/avif",
        size_bytes=100,
        image_properties=ImageProperties(width=16, height=8),
    )
