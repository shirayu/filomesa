"""Logical media inventory tests."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.inventory import ListUserMediaUseCase
from filomesa.usecase.media.inventory_models import ListUserMediaUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
@pytest.mark.parametrize("cursor", ["not-a-number", "-1", "1.5", ""])
async def test_list_rejects_invalid_or_negative_cursor(cursor: str) -> None:
    uow = StubUnitOfWork()
    user_id = uuid4()

    with pytest.raises(AppException) as exc_info:
        await ListUserMediaUseCase(uow).execute(ListUserMediaUseCaseRequest(user_id=user_id, cursor=cursor))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_list_returns_one_logical_asset_with_no_storage_key() -> None:
    uow = StubUnitOfWork()
    user_id = uuid4()
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="photo.png",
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
    await uow.media_asset_command.create(asset)

    result = await ListUserMediaUseCase(uow).execute(ListUserMediaUseCaseRequest(user_id=user_id))

    assert len(result.items) == 1
    assert result.items[0].media_asset_id == asset.id
    assert result.items[0].display_name == "photo.png"
    assert result.items[0].original_filename == "photo.png"
    assert result.items[0].source_size_bytes == 10
    assert result.items[0].original_variant_size_bytes == 8
    assert result.items[0].stored_size_bytes == 8
    assert result.items[0].referenced_session_count == 0
    assert len(result.items[0].variants) == 1
    assert result.summary.vision_count == 1
    assert result.summary.audio_count == 0
    assert result.summary.document_count == 0


@pytest.mark.asyncio
async def test_list_excludes_quarantined_and_deleting_assets() -> None:
    uow = StubUnitOfWork()
    user_id = uuid4()

    # Quarantined asset
    asset_quarantined = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.QUARANTINED,
        original_filename="quarantined.png",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        expires_at=None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{user_id}/asset-q/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    # Deleting asset
    asset_deleting = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.DELETING,
        original_filename="deleting.png",
        source_size_bytes=10,
        created_at=datetime.now(UTC),
        expires_at=None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{user_id}/asset-d/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    # Normal temporary asset
    asset_normal = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="normal.png",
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

    await uow.media_asset_command.create(asset_quarantined)
    await uow.media_asset_command.create(asset_deleting)
    await uow.media_asset_command.create(asset_normal)

    result = await ListUserMediaUseCase(uow).execute(ListUserMediaUseCaseRequest(user_id=user_id))

    assert len(result.items) == 1
    assert result.items[0].media_asset_id == asset_normal.id


@pytest.mark.asyncio
async def test_cleanup_user_media_claims_and_deletes() -> None:
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface
    from filomesa.usecase.media.inventory import CleanupUserMediaUseCase
    from filomesa.usecase.media.inventory_models import CleanupUserMediaUseCaseRequest

    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)
    user_id = uuid4()

    # Expired temporary asset
    expired_asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        original_filename="expired.png",
        source_size_bytes=10,
        created_at=datetime.now(UTC) - timedelta(days=2),
        expires_at=datetime.now(UTC) - timedelta(days=1),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{user_id}/asset1/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    await uow.media_asset_command.create(expired_asset)

    usecase = CleanupUserMediaUseCase(storage, uow)
    response = await usecase.execute(
        CleanupUserMediaUseCaseRequest(
            user_id=user_id,
            delete_orphaned_storage=False,
            delete_expired_pending=True,
        )
    )

    assert response.deleted_count == 1
    assert len(response.deleted_keys) == 1
    storage.delete_prefix.assert_called_once()


@pytest.mark.asyncio
async def test_cleanup_user_media_deletes_orphaned_but_keeps_referenced() -> None:
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface
    from filomesa.usecase.media.inventory import CleanupUserMediaUseCase
    from filomesa.usecase.media.inventory_models import CleanupUserMediaUseCaseRequest

    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)
    user_id = uuid4()

    def _persistent_asset(filename: str) -> MediaAsset:
        return MediaAsset(
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename=filename,
            source_size_bytes=10,
            created_at=datetime.now(UTC),
            expires_at=None,
            variants=[
                MediaVariant(
                    purpose=MediaPurpose.VISION,
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=MediaObjectKey(f"media/{user_id}/{filename}/original.avif"),
                    content_type="image/avif",
                    size_bytes=8,
                    image_properties=ImageProperties(width=10, height=10),
                )
            ],
        )

    orphaned_asset = await uow.media_asset_command.create(_persistent_asset("orphaned.png"))
    referenced_asset = await uow.media_asset_command.create(_persistent_asset("referenced.png"))
    stub_repo = uow.media_asset
    stub_repo.referenced_asset_ids.add(referenced_asset.id)

    usecase = CleanupUserMediaUseCase(storage, uow)
    response = await usecase.execute(
        CleanupUserMediaUseCaseRequest(
            user_id=user_id,
            delete_orphaned_storage=True,
            delete_expired_pending=False,
        )
    )

    assert response.deleted_count == 1
    assert await uow.media_asset.get_by_id(user_id, orphaned_asset.id) is None
    assert await uow.media_asset.get_by_id(user_id, referenced_asset.id) is not None


@pytest.mark.asyncio
async def test_list_returns_in_use_status() -> None:
    uow = StubUnitOfWork()
    user_id = uuid4()
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.png",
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

    from unittest.mock import AsyncMock

    uow.media_asset_list.list_by_owner = AsyncMock(
        spec=uow.media_asset_list.list_by_owner, return_value=[(asset, 1, True)]
    )
    uow.media_asset_list.get_summary_by_owner = AsyncMock(
        spec=uow.media_asset_list.get_summary_by_owner,
        return_value={
            "total_source_size_bytes": 10,
            "total_original_variant_size_bytes": 8,
            "total_stored_size_bytes": 8,
            "total_variants_count": 1,
            "temporary_count": 0,
            "in_use_count": 1,
            "unreferenced_count": 0,
            "vision_count": 1,
            "audio_count": 0,
            "document_count": 0,
        },
    )

    result = await ListUserMediaUseCase(uow).execute(ListUserMediaUseCaseRequest(user_id=user_id))

    assert len(result.items) == 1
    assert result.items[0].status == "in_use"


@pytest.mark.asyncio
async def test_cleanup_user_media_empty_claimed() -> None:
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface
    from filomesa.usecase.media.inventory import CleanupUserMediaUseCase
    from filomesa.usecase.media.inventory_models import CleanupUserMediaUseCaseRequest

    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)
    user_id = uuid4()

    uow.media_asset_cleanup.claim_user_cleanup_batch = AsyncMock(
        spec=uow.media_asset_cleanup.claim_user_cleanup_batch, return_value=[]
    )

    usecase = CleanupUserMediaUseCase(storage, uow)
    response = await usecase.execute(
        CleanupUserMediaUseCaseRequest(
            user_id=user_id,
            delete_orphaned_storage=False,
            delete_expired_pending=True,
        )
    )

    assert response.deleted_count == 0
    assert len(response.deleted_keys) == 0
    storage.delete_prefix.assert_not_called()


@pytest.mark.asyncio
async def test_list_returns_unreferenced_status() -> None:
    uow = StubUnitOfWork()
    user_id = uuid4()
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.png",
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

    from unittest.mock import AsyncMock

    uow.media_asset_list.list_by_owner = AsyncMock(
        spec=uow.media_asset_list.list_by_owner, return_value=[(asset, 0, False)]
    )
    uow.media_asset_list.get_summary_by_owner = AsyncMock(
        spec=uow.media_asset_list.get_summary_by_owner,
        return_value={
            "total_source_size_bytes": 10,
            "total_original_variant_size_bytes": 8,
            "total_stored_size_bytes": 8,
            "total_variants_count": 1,
            "temporary_count": 0,
            "in_use_count": 0,
            "unreferenced_count": 1,
            "vision_count": 1,
            "audio_count": 0,
            "document_count": 0,
        },
    )

    result = await ListUserMediaUseCase(uow).execute(ListUserMediaUseCaseRequest(user_id=user_id))

    assert len(result.items) == 1
    assert result.items[0].status == "unreferenced"
