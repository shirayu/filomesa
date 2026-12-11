"""Tests for the logical media asset aggregate."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import TypeAdapter

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
    OriginalFilename,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


def _image_variant(kind: MediaVariantKind = MediaVariantKind.ORIGINAL) -> MediaVariant:
    return MediaVariant(
        purpose=MediaPurpose.VISION,
        kind=kind,
        storage_key=MediaObjectKey.parse(f"media/user/asset/{kind.value}.avif"),
        content_type="image/avif",
        size_bytes=100,
        image_properties=ImageProperties(width=16, height=8),
    )


def test_temporary_asset_requires_expiry_and_original_variant() -> None:
    asset = MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="photo.avif",
        source_size_bytes=120,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        variants=[_image_variant()],
    )

    assert asset.state is MediaAssetState.TEMPORARY
    assert asset.variants[0].is_preview_candidate()


def test_make_persistent_clears_expiry() -> None:
    asset = MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="photo.avif",
        source_size_bytes=120,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        variants=[_image_variant()],
    )

    asset.make_persistent()

    assert asset.state is MediaAssetState.PERSISTENT
    assert asset.expires_at is None


def test_original_filename_normalizes_windows_path_and_unicode() -> None:
    adapter: TypeAdapter[str] = TypeAdapter(OriginalFilename)

    assert adapter.validate_python("C:\\upload\\re\u0301sume\u0301.avif") == "r\u00e9sum\u00e9.avif"


def test_audio_rejects_thumbnail_variant() -> None:
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.AUDIO,
            kind=MediaVariantKind.THUMBNAIL,
            storage_key=MediaObjectKey.parse("media/user/asset/thumbnail.avif"),
            content_type="audio/mpeg",
            size_bytes=100,
        )


def test_media_variant_validation_failures() -> None:
    # 1. MediaVariant._validate_vision
    # image_properties is None
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=MediaObjectKey.parse("media/user/asset/orig.jpg"),
            content_type="image/jpeg",
            size_bytes=100,
            image_properties=None,
        )
    # audio_properties is set
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=MediaObjectKey.parse("media/user/asset/orig.jpg"),
            content_type="image/jpeg",
            size_bytes=100,
            image_properties=ImageProperties(width=16, height=8),
            audio_properties=AudioProperties(duration_seconds=120),
        )

    # 2. MediaVariant._validate_audio
    # kind is not ORIGINAL
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.AUDIO,
            kind=MediaVariantKind.THUMBNAIL,
            storage_key=MediaObjectKey.parse("media/user/asset/thumb.mp3"),
            content_type="audio/mpeg",
            size_bytes=100,
            audio_properties=AudioProperties(duration_seconds=10.0),
        )
    # audio_properties is None
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.AUDIO,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=MediaObjectKey.parse("media/user/asset/orig.mp3"),
            content_type="audio/mpeg",
            size_bytes=100,
            audio_properties=None,
        )

    # 3. MediaVariant._validate_document
    # kind is not ORIGINAL
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.DOCUMENT,
            kind=MediaVariantKind.THUMBNAIL,
            storage_key=MediaObjectKey.parse("media/user/asset/thumb.pdf"),
            content_type="application/pdf",
            size_bytes=100,
        )
    # image_properties is set
    with pytest.raises(AppException):
        MediaVariant(
            purpose=MediaPurpose.DOCUMENT,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=MediaObjectKey.parse("media/user/asset/orig.pdf"),
            content_type="application/pdf",
            size_bytes=100,
            image_properties=ImageProperties(width=16, height=8),
        )


def test_media_asset_validation_failures() -> None:
    now = datetime.now(UTC)

    # 4. MediaAsset.validate_aggregate
    # variant.purpose must match its asset
    v_vision = _image_variant()
    with pytest.raises(ValueError, match="Variant purpose must match its asset"):
        MediaAsset(
            owner_user_id=uuid4(),
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.DOCUMENT,  # mismatch
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="doc.pdf",
            source_size_bytes=100,
            created_at=now,
            variants=[v_vision],
        )

    # 5. Variant kind must be unique within an asset
    v_orig_1 = _image_variant(MediaVariantKind.ORIGINAL)
    v_orig_2 = _image_variant(MediaVariantKind.ORIGINAL)
    with pytest.raises(ValueError, match="Variant kind must be unique within an asset"):
        MediaAsset(
            owner_user_id=uuid4(),
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            source_size_bytes=100,
            created_at=now,
            variants=[v_orig_1, v_orig_2],
        )

    # 6. Media asset requires an original variant
    v_thumb = _image_variant(MediaVariantKind.THUMBNAIL)
    with pytest.raises(ValueError, match="Media asset requires an original variant"):
        MediaAsset(
            owner_user_id=uuid4(),
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            source_size_bytes=100,
            created_at=now,
            variants=[v_thumb],
        )

    # 7. Temporary media asset requires an expiry
    v_orig = _image_variant(MediaVariantKind.ORIGINAL)
    with pytest.raises(ValueError, match="Temporary media asset requires an expiry"):
        MediaAsset(
            owner_user_id=uuid4(),
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.TEMPORARY,
            original_filename="photo.jpg",
            source_size_bytes=100,
            created_at=now,
            expires_at=None,  # invalid for TEMPORARY
            variants=[v_orig],
        )

    # 8. Only temporary media assets may expire
    with pytest.raises(ValueError, match="Only temporary media assets may expire"):
        MediaAsset(
            owner_user_id=uuid4(),
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            source_size_bytes=100,
            created_at=now,
            expires_at=now + timedelta(hours=1),  # invalid for PERSISTENT
            variants=[v_orig],
        )


def test_media_asset_claim_deletion_and_quarantine() -> None:
    now = datetime.now(UTC)
    v_orig = _image_variant()

    asset = MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.jpg",
        source_size_bytes=120,
        created_at=now,
        variants=[v_orig],
    )

    # claim_deletion transitions state to DELETING
    asset.claim_deletion()
    assert asset.state is MediaAssetState.DELETING

    # 9. claim_deletion on invalid state should raise AppException
    with pytest.raises(AppException):
        asset.claim_deletion()  # already DELETING, which is invalid to claim again

    # 10. quarantine transitions state to QUARANTINED and clears expires_at
    asset2 = MediaAsset(
        owner_user_id=uuid4(),
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="photo2.jpg",
        source_size_bytes=120,
        created_at=now,
        expires_at=now + timedelta(hours=1),
        variants=[v_orig],
    )
    asset2.quarantine()
    assert asset2.state is MediaAssetState.QUARANTINED
    assert asset2.expires_at is None


def test_media_variant_is_preview_candidate() -> None:
    # VISION purpose and THUMBNAIL/RESIZED/ORIGINAL kinds should be preview candidates
    v_thumb = _image_variant(MediaVariantKind.THUMBNAIL)
    assert v_thumb.is_preview_candidate() is True

    # DOCUMENT purpose should NOT be preview candidates
    v_doc = MediaVariant(
        purpose=MediaPurpose.DOCUMENT,
        kind=MediaVariantKind.ORIGINAL,
        storage_key=MediaObjectKey.parse("media/user/asset/orig.pdf"),
        content_type="application/pdf",
        size_bytes=100,
    )
    assert v_doc.is_preview_candidate() is False


def test_media_variant_belongs_to_purpose() -> None:
    v = _image_variant()
    assert v.belongs_to_purpose(MediaPurpose.VISION) is True
    assert v.belongs_to_purpose(MediaPurpose.AUDIO) is False
