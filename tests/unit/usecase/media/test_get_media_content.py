"""Tests for authenticated media content retrieval."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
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
from filomesa.usecase.media.get_media_content import GetMediaContentUseCase
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "representation",
    [MediaRepresentation.DISPLAY, MediaRepresentation.FULL, MediaRepresentation.DOWNLOAD],
)
async def test_audio_content_is_read_for_all_public_representations(representation: MediaRepresentation) -> None:
    """Audio display, full, and download URLs all serve the original bytes."""
    user_id = uuid4()
    storage_key = MediaObjectKey(f"media/{user_id}/asset/original.wav")
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.AUDIO,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="speech.wav",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.AUDIO,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="audio/wav",
                size_bytes=8,
                audio_properties=AudioProperties(duration_seconds=1.0),
            )
        ],
    )
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.return_value = b"wav-data"

    result = await GetMediaContentUseCase(storage, uow).execute(
        user_id=user_id,
        media_asset_id=asset.id,
        representation=representation,
    )

    assert result.data == b"wav-data"
    assert result.content_type == "audio/wav"
    storage.get.assert_awaited_once_with(storage_key)


@pytest.mark.asyncio
async def test_download_filename_matches_selected_variant_content_type() -> None:
    user_id = uuid4()
    storage_key = MediaObjectKey(f"media/{user_id}/asset/original.avif")
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="photo.jpg",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.return_value = b"avif"

    result = await GetMediaContentUseCase(storage, uow).execute(
        user_id=user_id,
        media_asset_id=asset.id,
        representation=MediaRepresentation.DOWNLOAD,
    )

    assert result.download_filename == "photo.avif"
    storage.get.assert_awaited_once_with(storage_key)


@pytest.mark.asyncio
@pytest.mark.parametrize("state", [MediaAssetState.DELETING, MediaAssetState.QUARANTINED])
async def test_get_media_content_deleting_or_quarantined(state: MediaAssetState) -> None:
    user_id = uuid4()
    # Create asset in either DELETING or QUARANTINED state
    deleting_asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="photo.jpg",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        expires_at=None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{user_id}/asset/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(deleting_asset)
    storage = AsyncMock(spec=MediaStorageInterface)

    # Executing for DELETING or QUARANTINED asset should raise MEDIA_INTEGRITY_ERROR
    with pytest.raises(AppException) as exc_info:
        await GetMediaContentUseCase(storage, uow).execute(
            user_id=user_id,
            media_asset_id=deleting_asset.id,
            representation=MediaRepresentation.DOWNLOAD,
        )
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_INTEGRITY_ERROR


@pytest.mark.asyncio
async def test_get_media_content_storage_missing() -> None:
    user_id = uuid4()
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="photo.jpg",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{user_id}/asset/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)

    # storage.get throws KeyError
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.side_effect = KeyError("Not found")

    with pytest.raises(AppException) as exc_info:
        await GetMediaContentUseCase(storage, uow).execute(
            user_id=user_id,
            media_asset_id=asset.id,
            representation=MediaRepresentation.DOWNLOAD,
        )
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_INTEGRITY_ERROR


@pytest.mark.asyncio
async def test_get_media_content_ownership_mismatch_not_found() -> None:
    owner_id = uuid4()
    other_user_id = uuid4()
    asset = MediaAsset(
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.jpg",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        expires_at=None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{owner_id}/asset/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)
    storage = AsyncMock(spec=MediaStorageInterface)

    with pytest.raises(AppException) as exc_info:
        await GetMediaContentUseCase(storage, uow).execute(
            user_id=other_user_id,
            media_asset_id=asset.id,
            representation=MediaRepresentation.DOWNLOAD,
        )
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND


@pytest.mark.asyncio
async def test_get_media_content_asset_not_found() -> None:
    user_id = uuid4()
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    with pytest.raises(AppException) as exc_info:
        await GetMediaContentUseCase(storage, uow).execute(
            user_id=user_id,
            media_asset_id=uuid4(),
            representation=MediaRepresentation.DOWNLOAD,
        )
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND
