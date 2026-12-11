"""Tests for listing chat sessions/messages that reference a media asset."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.media_reference import MediaReference
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCase
from tests.unit.stubs.media_reference_repositories import StubMediaReferenceQueryRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _asset(user_id: UserId) -> MediaAsset:
    return MediaAsset(
        owner_user_id=user_id,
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
                storage_key=MediaObjectKey(f"media/{user_id}/asset/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )


@pytest.mark.asyncio
async def test_get_media_references_returns_stubbed_references() -> None:
    user_id = uuid4()
    asset = _asset(user_id)
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)

    reference = MediaReference(
        session_id=uuid4(),
        session_title="Trip planning",
        message_id=uuid4(),
        message_role=MessageRole.USER,
        created_at=datetime.now(UTC) - timedelta(hours=1),
    )
    repo: StubMediaReferenceQueryRepository = uow.media_reference_query  # pyright: ignore[reportAssignmentType]  # StubUnitOfWork.media_reference_query is typed via Protocol
    repo.references_by_asset[asset.id] = [reference]

    result = await GetMediaReferencesUseCase(uow).execute(user_id=user_id, media_asset_id=asset.id)

    assert len(result.items) == 1
    item = result.items[0]
    assert item.session_id == reference.session_id
    assert item.session_title == "Trip planning"
    assert item.message_id == reference.message_id
    assert item.message_role == MessageRole.USER
    assert repo.reference_calls == [(user_id, asset.id)]


@pytest.mark.asyncio
async def test_get_media_references_asset_not_found() -> None:
    user_id = uuid4()
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await GetMediaReferencesUseCase(uow).execute(user_id=user_id, media_asset_id=uuid4())
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND


@pytest.mark.asyncio
async def test_get_media_references_ownership_mismatch_not_found() -> None:
    owner_id = uuid4()
    other_user_id = uuid4()
    asset = _asset(owner_id)
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(asset)

    with pytest.raises(AppException) as exc_info:
        await GetMediaReferencesUseCase(uow).execute(user_id=other_user_id, media_asset_id=asset.id)
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND
