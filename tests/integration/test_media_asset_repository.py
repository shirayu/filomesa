"""Integration tests for media asset repository."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.media_models import (
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.repositories.media_asset import MediaAssetRepositoryImpl
from tests.integration.conftest import create_test_user


@pytest.mark.asyncio
async def test_media_asset_repository_create_and_get(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    repository = MediaAssetRepositoryImpl(db_session)

    asset_id = uuid.uuid4()
    now = datetime.now(UTC)

    # 1. Create MediaAsset with variants
    variant_orig = MediaVariant(
        purpose=MediaPurpose.VISION,
        kind=MediaVariantKind.ORIGINAL,
        storage_key=MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original"),
        content_type="image/jpeg",
        size_bytes=1000,
        image_properties=ImageProperties(width=800, height=600),
    )
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="test.jpg",
        source_size_bytes=1000,
        created_at=now,
        expires_at=None,
        variants=[variant_orig],
    )

    created_asset = await repository.create(asset)
    assert created_asset.id == asset_id

    # 2. get_by_id and get_by_id_for_update
    fetched = await repository.get_by_id(user_id, asset_id)
    assert fetched is not None
    assert fetched.id == asset_id
    assert fetched.original_filename == "test.jpg"
    assert len(fetched.variants) == 1
    assert fetched.variants[0].image_properties is not None
    assert fetched.variants[0].image_properties.width == 800

    fetched_update = await repository.get_by_id_for_update(user_id, asset_id)
    assert fetched_update is not None
    assert fetched_update.id == asset_id

    # Non-existent ID should return None
    assert await repository.get_by_id(user_id, uuid.uuid4()) is None
    assert await repository.get_by_id(uuid.uuid4(), asset_id) is None


@pytest.mark.asyncio
async def test_media_asset_repository_get_with_none_properties(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    repository = MediaAssetRepositoryImpl(db_session)

    asset_id = uuid.uuid4()
    now = datetime.now(UTC)

    # Insert raw models directly to check behavior when properties are None or variants are empty
    # Document has no properties
    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.DOCUMENT,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="doc.pdf",
            source_size_bytes=2000,
            created_at=now,
            expires_at=None,
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.DOCUMENT,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=f"media/{user_id}/{asset_id}/original",
            content_type="application/pdf",
            size_bytes=2000,
            image_properties=None,
            audio_properties=None,
        )
    )
    await db_session.flush()

    fetched = await repository.get_by_id(user_id, asset_id)
    assert fetched is not None
    assert fetched.variants[0].image_properties is None
    assert fetched.variants[0].audio_properties is None


@pytest.mark.asyncio
async def test_list_by_owner_sorting_and_filtering(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    repository = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    # Insert assets with details deliberately decorrelated across sort keys, so that
    # sorting by name/size cannot coincide with (and thus be masked by) sorting by
    # created_at: name order is a < b < c, size order is c < a < b, and created_at
    # order (newest first) is a, c, b.
    # Asset A: temporary, created now (newest), size 200, name "a.jpg"
    # Asset B: persistent, created now - 2hr (oldest), size 300, name "b.jpg"
    # Asset C: persistent, created now - 1hr (middle), size 100, name "c.jpg"

    asset_ids: list[uuid.UUID] = []
    details = [
        ("a.jpg", 200, now, MediaAssetState.TEMPORARY, now + timedelta(hours=1)),
        ("b.jpg", 300, now - timedelta(hours=2), MediaAssetState.PERSISTENT, None),
        ("c.jpg", 100, now - timedelta(hours=1), MediaAssetState.PERSISTENT, None),
    ]

    for filename, size, created, state, expires in details:
        aid = uuid.uuid4()
        asset_ids.append(aid)
        db_session.add(
            MediaAssetModel(
                id=aid,
                owner_user_id=user_id,
                source=MediaSource.UPLOAD,
                purpose=MediaPurpose.VISION,
                processing_source=MediaProcessingSource.RAW,
                state=state,
                original_filename=filename,
                source_size_bytes=size,
                created_at=created,
                expires_at=expires,
            )
        )
        db_session.add(
            MediaVariantModel(
                media_asset_id=aid,
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=f"media/{user_id}/{aid}/original",
                content_type="image/jpeg",
                size_bytes=size,
                image_properties={"width": 10, "height": 10},
            )
        )
    await db_session.flush()

    # 1. Test sorts (each sort key produces an order distinct from the others,
    # since name/size/created_at are deliberately decorrelated above; this ensures
    # a sort implementation bug that silently falls back to created_at ordering
    # is actually caught).
    # created_asc (oldest first) -> B, C, A
    res = await repository.list_by_owner(user_id, sort="created_asc", limit=10, offset=0)
    assert [x[0].id for x in res] == [asset_ids[1], asset_ids[2], asset_ids[0]]

    # created_desc (default, newest first) -> A, C, B
    res = await repository.list_by_owner(user_id, limit=10, offset=0)
    assert [x[0].id for x in res] == [asset_ids[0], asset_ids[2], asset_ids[1]]

    # name_asc -> a, b, c
    res = await repository.list_by_owner(user_id, sort="name_asc", limit=10, offset=0)
    assert [x[0].id for x in res] == [asset_ids[0], asset_ids[1], asset_ids[2]]

    # size_desc -> b (300), a (200), c (100)
    res = await repository.list_by_owner(user_id, sort="size_desc", limit=10, offset=0)
    assert [x[0].id for x in res] == [asset_ids[1], asset_ids[0], asset_ids[2]]

    # 2. Test status filters
    # temporary -> A only
    res_temp = await repository.list_by_owner(user_id, status="temporary", limit=10, offset=0)
    assert len(res_temp) == 1
    assert res_temp[0][0].id == asset_ids[0]

    # unreferenced -> B, C (A is temporary, so not considered persistent-unreferenced)
    res_unref = await repository.list_by_owner(user_id, status="unreferenced", limit=10, offset=0)
    assert {x[0].id for x in res_unref} == {asset_ids[1], asset_ids[2]}


@pytest.mark.asyncio
async def test_find_existing_storage_keys(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    repository = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    aid = uuid.uuid4()
    db_session.add(
        MediaAssetModel(
            id=aid,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="a.jpg",
            source_size_bytes=100,
            created_at=now,
            expires_at=None,
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=aid,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key="test_key_1",
            content_type="image/jpeg",
            size_bytes=100,
            image_properties={"width": 10, "height": 10},
        )
    )
    await db_session.flush()

    key1 = MediaObjectKey.parse("test_key_1")
    key2 = MediaObjectKey.parse("test_key_2")

    # Empty list
    assert await repository.find_existing_storage_keys([]) == set()

    # One exists, one does not
    found = await repository.find_existing_storage_keys([key1, key2])
    assert found == {key1}
