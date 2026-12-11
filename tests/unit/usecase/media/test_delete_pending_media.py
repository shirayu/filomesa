"""Tests for DeletePendingMediaUseCase."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
)
from filomesa.usecase.media.delete_pending_media import DeletePendingMediaUseCase
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.media.conftest import image_variant as _image_variant


def _asset(
    *,
    user_id: uuid.UUID,
    asset_id: uuid.UUID,
    state: MediaAssetState = MediaAssetState.TEMPORARY,
) -> MediaAsset:
    return MediaAsset(
        id=asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="photo.jpg",
        source_size_bytes=120,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) if state is MediaAssetState.TEMPORARY else None,
        variants=[_image_variant(user_id, asset_id)],
    )


@pytest.mark.asyncio
async def test_delete_pending_media_skips_missing_and_deletes_existing_temporary() -> None:
    user_id = uuid4()
    existing_id = uuid4()
    missing_id = uuid4()
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(_asset(user_id=user_id, asset_id=existing_id))

    storage = AsyncMock(spec=MediaStorageInterface)
    result = await DeletePendingMediaUseCase(storage, uow).execute(
        user_id=user_id,
        media_asset_ids=[missing_id, existing_id],
    )

    assert result.deleted_asset_ids == (existing_id,)
    stub_repo = uow.media_asset
    assert existing_id not in stub_repo.assets
    storage.delete_prefix.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_pending_media_skips_duplicate_ids() -> None:
    user_id = uuid4()
    asset_id = uuid4()
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(_asset(user_id=user_id, asset_id=asset_id))

    storage = AsyncMock(spec=MediaStorageInterface)
    result = await DeletePendingMediaUseCase(storage, uow).execute(
        user_id=user_id,
        media_asset_ids=[asset_id, asset_id],
    )

    assert result.deleted_asset_ids == (asset_id,)
    storage.delete_prefix.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_pending_media_skips_in_use_and_other_user_assets() -> None:
    user_id = uuid4()
    other_user_id = uuid4()
    in_use_id = uuid4()
    other_user_asset_id = uuid4()
    temporary_id = uuid4()
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(_asset(user_id=user_id, asset_id=in_use_id, state=MediaAssetState.PERSISTENT))
    await uow.media_asset_command.create(_asset(user_id=other_user_id, asset_id=other_user_asset_id))
    await uow.media_asset_command.create(_asset(user_id=user_id, asset_id=temporary_id))

    storage = AsyncMock(spec=MediaStorageInterface)
    result = await DeletePendingMediaUseCase(storage, uow).execute(
        user_id=user_id,
        media_asset_ids=[in_use_id, other_user_asset_id, temporary_id],
    )

    assert result.deleted_asset_ids == (temporary_id,)
    stub_repo = uow.media_asset
    assert in_use_id in stub_repo.assets
    assert other_user_asset_id in stub_repo.assets
    assert temporary_id not in stub_repo.assets


@pytest.mark.asyncio
async def test_delete_pending_media_returns_only_storage_deleted_assets() -> None:
    user_id = uuid4()
    failed_id = uuid4()
    deleted_id = uuid4()
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(_asset(user_id=user_id, asset_id=failed_id))
    await uow.media_asset_command.create(_asset(user_id=user_id, asset_id=deleted_id))

    storage = AsyncMock(spec=MediaStorageInterface)
    storage.delete_prefix.side_effect = [Exception("storage error"), None]
    result = await DeletePendingMediaUseCase(storage, uow).execute(
        user_id=user_id,
        media_asset_ids=[failed_id, deleted_id],
    )

    assert result.deleted_asset_ids == (deleted_id,)
    stub_repo = uow.media_asset
    assert failed_id in stub_repo.assets
    assert deleted_id not in stub_repo.assets
