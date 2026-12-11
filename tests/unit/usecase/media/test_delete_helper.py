"""Tests for delete_helper."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.delete_helper import (
    _derive_asset_prefix,
    delete_claimed_assets_storage_and_db,
    delete_claimed_assets_storage_and_db_uow_entered,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_delete_claimed_assets_empty() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    # 1. claimed is empty list
    del_count, err_count = await delete_claimed_assets_storage_and_db(uow, storage, [])
    assert del_count == 0
    assert err_count == 0
    storage.delete.assert_not_called()
    storage.delete_prefix.assert_not_called()


@pytest.mark.asyncio
async def test_delete_claimed_assets_prefix_success() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    asset_id = uuid4()
    key1 = MediaObjectKey.parse(f"media/user/{asset_id}/orig.jpg")
    key2 = MediaObjectKey.parse(f"media/user/{asset_id}/thumb.jpg")

    # Mock delete_claimed on UOW
    uow.media_asset_cleanup.delete_claimed = AsyncMock(
        spec=uow.media_asset_cleanup.delete_claimed,
        return_value=1,
    )

    # 2. _derive_asset_prefix is valid (prefix is media/user/asset_id/)
    del_count, err_count = await delete_claimed_assets_storage_and_db(uow, storage, [(asset_id, [key1, key2])])

    assert del_count == 1
    assert err_count == 0
    storage.delete_prefix.assert_awaited_once()
    storage.delete.assert_not_called()
    uow.media_asset_cleanup.delete_claimed.assert_awaited_once_with([asset_id])


@pytest.mark.asyncio
async def test_delete_claimed_assets_individual_success() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    asset_id = uuid4()
    # Keys with different paths, so prefix is None
    key1 = MediaObjectKey.parse("media/user1/asset1/orig.jpg")
    key2 = MediaObjectKey.parse("media/user2/asset2/thumb.jpg")

    uow.media_asset_cleanup.delete_claimed = AsyncMock(
        spec=uow.media_asset_cleanup.delete_claimed,
        return_value=1,
    )

    # 2. _derive_asset_prefix is invalid -> falls back to individual delete
    del_count, err_count = await delete_claimed_assets_storage_and_db(uow, storage, [(asset_id, [key1, key2])])

    assert del_count == 1
    assert err_count == 0
    storage.delete_prefix.assert_not_called()
    assert storage.delete.call_count == 2
    storage.delete.assert_any_call(key1)
    storage.delete.assert_any_call(key2)


@pytest.mark.asyncio
async def test_delete_claimed_assets_with_errors() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    asset_id_1 = uuid4()
    asset_id_2 = uuid4()

    key1 = MediaObjectKey.parse(f"media/user/{asset_id_1}/orig.jpg")
    key2 = MediaObjectKey.parse(f"media/user/{asset_id_2}/orig.jpg")

    # 3. First deletion throws exception, second succeeds
    storage.delete_prefix.side_effect = [Exception("Storage error"), None]
    uow.media_asset_cleanup.delete_claimed = AsyncMock(
        spec=uow.media_asset_cleanup.delete_claimed,
        return_value=1,
    )

    del_count, err_count = await delete_claimed_assets_storage_and_db(
        uow,
        storage,
        [
            (asset_id_1, [key1]),
            (asset_id_2, [key2]),
        ],
    )

    assert del_count == 1
    assert err_count == 1
    # Only asset_id_2 succeeded, so delete_claimed is called with asset_id_2
    uow.media_asset_cleanup.delete_claimed.assert_awaited_once_with([asset_id_2])


@pytest.mark.asyncio
async def test_delete_claimed_assets_all_failed_skips_db() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    asset_id = uuid4()
    key = MediaObjectKey.parse(f"media/user/{asset_id}/orig.jpg")

    # 8. All failed -> DB deletion is skipped
    storage.delete_prefix.side_effect = Exception("Storage error")
    uow.media_asset_cleanup.delete_claimed = AsyncMock(
        spec=uow.media_asset_cleanup.delete_claimed,
    )

    del_count, err_count = await delete_claimed_assets_storage_and_db(uow, storage, [(asset_id, [key])])

    assert del_count == 0
    assert err_count == 1
    uow.media_asset_cleanup.delete_claimed.assert_not_called()


@pytest.mark.asyncio
async def test_delete_claimed_assets_uow_entered_empty_claimed() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    deleted_ids, err_count = await delete_claimed_assets_storage_and_db_uow_entered(uow, storage, [])

    assert deleted_ids == []
    assert err_count == 0
    storage.delete_prefix.assert_not_called()


@pytest.mark.asyncio
async def test_delete_claimed_assets_uow_entered_deletes_using_already_open_uow() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    asset_id = uuid4()
    key1 = MediaObjectKey.parse(f"media/user/{asset_id}/orig.jpg")
    key2 = MediaObjectKey.parse(f"media/user/{asset_id}/thumb.jpg")
    uow.media_asset_cleanup.delete_claimed = AsyncMock(
        spec=uow.media_asset_cleanup.delete_claimed,
        return_value=1,
    )

    async with uow:
        deleted_ids, err_count = await delete_claimed_assets_storage_and_db_uow_entered(
            uow, storage, [(asset_id, [key1, key2])]
        )

    assert deleted_ids == [asset_id]
    assert err_count == 0
    storage.delete_prefix.assert_awaited_once()
    uow.media_asset_cleanup.delete_claimed.assert_awaited_once_with([asset_id])


def test_derive_asset_prefix() -> None:
    # 4. _derive_asset_prefix with empty list
    assert _derive_asset_prefix([]) is None

    # 5. Key without "/"
    assert _derive_asset_prefix([MediaObjectKey.parse("nolashenkey")]) is None

    # 6. Keys with different prefixes
    key1 = MediaObjectKey.parse("a/b/c.jpg")
    key2 = MediaObjectKey.parse("a/x/c.jpg")
    assert _derive_asset_prefix([key1, key2]) is None

    # 7. MediaObjectPrefix.parse throws exception (e.g. prefix is empty or invalid format)
    from unittest.mock import patch

    with patch(
        "filomesa.usecase.media.delete_helper.MediaObjectPrefix.parse", side_effect=ValueError("Invalid prefix")
    ):
        key3 = MediaObjectKey.parse("media/user/asset/orig.jpg")
        assert _derive_asset_prefix([key3]) is None

    key3 = MediaObjectKey.parse("media/user/asset/orig.jpg")
    key4 = MediaObjectKey.parse("media/user/asset/thumb.jpg")
    prefix = _derive_asset_prefix([key3, key4])
    assert prefix is not None
    assert prefix.to_wire_value() == "media/user/asset/"


@pytest.mark.asyncio
async def test_delete_claimed_assets_individual_errors() -> None:
    uow = StubUnitOfWork()
    storage = AsyncMock(spec=MediaStorageInterface)

    asset_id = uuid4()
    # Keys with different paths, so prefix is None (individual delete fallback)
    key1 = MediaObjectKey.parse("media/user1/asset1/orig.jpg")
    key2 = MediaObjectKey.parse("media/user2/asset2/thumb.jpg")

    # storage.delete throws error for first key, succeeds for second
    storage.delete.side_effect = [Exception("Storage delete error"), None]
    uow.media_asset_cleanup.delete_claimed = AsyncMock(
        spec=uow.media_asset_cleanup.delete_claimed,
        return_value=1,
    )

    del_count, err_count = await delete_claimed_assets_storage_and_db(uow, storage, [(asset_id, [key1, key2])])

    assert del_count == 0  # DB deletion skipped because of errors
    assert err_count == 1
    storage.delete.assert_called_once_with(key1)
    uow.media_asset_cleanup.delete_claimed.assert_not_called()
