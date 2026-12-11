"""Media representation selector tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_representation import select_media_variant
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaRepresentation,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


def _asset(kinds: list[MediaVariantKind]) -> MediaAsset:
    return MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=kind,
                storage_key=MediaObjectKey(f"media/user/asset/{kind.value}.avif"),
                content_type="image/avif",
                size_bytes=1,
                image_properties=ImageProperties(width=1, height=1),
            )
            for kind in kinds
        ],
    )


@pytest.mark.parametrize(
    ("representation", "kinds", "expected"),
    [
        (
            MediaRepresentation.PREVIEW,
            [MediaVariantKind.ORIGINAL, MediaVariantKind.RESIZED, MediaVariantKind.THUMBNAIL],
            MediaVariantKind.THUMBNAIL,
        ),
        (
            MediaRepresentation.PREVIEW,
            [MediaVariantKind.ORIGINAL, MediaVariantKind.RESIZED],
            MediaVariantKind.RESIZED,
        ),
        (MediaRepresentation.PREVIEW, [MediaVariantKind.ORIGINAL], MediaVariantKind.ORIGINAL),
        (MediaRepresentation.DISPLAY, [MediaVariantKind.ORIGINAL], MediaVariantKind.ORIGINAL),
        (MediaRepresentation.FULL, [MediaVariantKind.ORIGINAL], MediaVariantKind.ORIGINAL),
        (MediaRepresentation.DOWNLOAD, [MediaVariantKind.ORIGINAL], MediaVariantKind.ORIGINAL),
    ],
)
def test_select_media_variant(
    representation: MediaRepresentation,
    kinds: list[MediaVariantKind],
    expected: MediaVariantKind,
) -> None:
    assert select_media_variant(_asset(kinds), representation).kind is expected


@pytest.mark.parametrize(
    "representation",
    [MediaRepresentation.DISPLAY, MediaRepresentation.FULL, MediaRepresentation.DOWNLOAD],
)
def test_select_media_variant_audio_uses_original_for_public_representations(
    representation: MediaRepresentation,
) -> None:
    """Audio has one original variant, reused by every public non-preview representation."""
    audio_asset = MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.AUDIO,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.AUDIO,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey("media/user/asset/orig.mp3"),
                content_type="audio/mpeg",
                size_bytes=100,
                audio_properties=AudioProperties(duration_seconds=10.0),
            )
        ],
    )

    variant = select_media_variant(audio_asset, representation)
    assert variant.kind is MediaVariantKind.ORIGINAL


def test_select_media_variant_audio_rejects_preview() -> None:
    """Audio does not expose a preview representation."""
    audio_asset = MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.AUDIO,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.AUDIO,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey("media/user/asset/orig.mp3"),
                content_type="audio/mpeg",
                size_bytes=100,
                audio_properties=AudioProperties(duration_seconds=10.0),
            )
        ],
    )

    with pytest.raises(AppException) as exc_info:
        select_media_variant(audio_asset, MediaRepresentation.PREVIEW)
    assert exc_info.value.error_code == MediaErrorCode.INVALID_PURPOSE


def test_select_media_variant_integrity_error() -> None:
    asset_no_variants = MediaAsset.model_construct(
        purpose=MediaPurpose.VISION,
        variants=[],
    )
    with pytest.raises(AppException) as exc_info:
        select_media_variant(asset_no_variants, MediaRepresentation.PREVIEW)
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_INTEGRITY_ERROR


def test_select_media_variant_rejects_unsupported_purpose() -> None:
    """Purposes with no defined selection policy (e.g. DOCUMENT) are rejected, not silently matched."""
    document_asset = MediaAsset.model_construct(
        purpose=MediaPurpose.DOCUMENT,
        variants=[],
    )
    with pytest.raises(AppException) as exc_info:
        select_media_variant(document_asset, MediaRepresentation.FULL)
    assert exc_info.value.error_code == MediaErrorCode.INVALID_PURPOSE
