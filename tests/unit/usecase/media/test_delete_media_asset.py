"""Tests for DeleteMediaAssetUseCase."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
)
from filomesa.usecase.media.delete_media_asset import DeleteMediaAssetUseCase
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.media.conftest import image_variant as _image_variant


@pytest.mark.asyncio
async def test_delete_media_asset_success() -> None:
    user_id = uuid4()
    asset_id = uuid4()
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.jpg",
        source_size_bytes=120,
        created_at=datetime.now(UTC),
        variants=[_image_variant(user_id, asset_id)],
    )

    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)

    storage = AsyncMock(spec=MediaStorageInterface)
    usecase = DeleteMediaAssetUseCase(storage, uow)

    result = await usecase.execute(user_id=user_id, media_asset_id=asset_id)

    assert result.media_asset_id == asset_id
    # Assert DB and storage cleanup (delete_claimed_assets_storage_and_db) is executed
    stub_repo = uow.media_asset
    assert asset_id not in stub_repo.assets
    storage.delete_prefix.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_media_asset_not_found_raises() -> None:
    user_id = uuid4()
    asset_id = uuid4()

    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)
    usecase = DeleteMediaAssetUseCase(storage, uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(user_id=user_id, media_asset_id=asset_id)

    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND


@pytest.mark.asyncio
async def test_delete_media_asset_ownership_mismatch_not_found() -> None:
    owner_id = uuid4()
    other_user_id = uuid4()
    asset_id = uuid4()
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.jpg",
        source_size_bytes=120,
        created_at=datetime.now(UTC),
        variants=[_image_variant(owner_id, asset_id)],
    )

    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)

    storage = AsyncMock(spec=MediaStorageInterface)
    usecase = DeleteMediaAssetUseCase(storage, uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(user_id=other_user_id, media_asset_id=asset_id)

    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND
    stub_repo = uow.media_asset
    assert asset_id in stub_repo.assets  # Not deleted


@pytest.mark.asyncio
async def test_delete_media_asset_temporary_only() -> None:
    user_id = uuid4()
    asset_id = uuid4()

    # 1. Create a PERSISTENT asset
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.jpg",
        source_size_bytes=120,
        created_at=datetime.now(UTC),
        variants=[_image_variant(user_id, asset_id)],
    )

    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)

    storage = AsyncMock(spec=MediaStorageInterface)
    usecase = DeleteMediaAssetUseCase(storage, uow)

    # Calling with temporary_only=True on PERSISTENT asset should raise not found (None returned by claim)
    with pytest.raises(AppException) as exc_info:
        await usecase.execute(user_id=user_id, media_asset_id=asset_id, temporary_only=True)

    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND
    stub_repo = uow.media_asset
    assert asset_id in stub_repo.assets  # Not deleted
