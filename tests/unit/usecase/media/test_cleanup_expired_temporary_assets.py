"""Unit tests for CleanupExpiredTemporaryAssetsUseCase."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.repositories.media_asset_cleanup_repository import MediaAssetCleanupRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.usecase.media.cleanup_expired_temporary_assets import (
    CleanupExpiredTemporaryAssetsUseCase,
    CleanupExpiredTemporaryAssetsUseCaseRequest,
)
from filomesa.usecase.media.delete_helper import _derive_asset_prefix

_USER_ID = uuid.uuid4()


def _asset_id() -> MediaAssetId:
    return uuid.uuid4()


def _storage_keys(asset_id: MediaAssetId) -> list[MediaObjectKey]:
    return [
        MediaObjectKey.parse(f"media/{_USER_ID}/{asset_id}/original.avif"),
        MediaObjectKey.parse(f"media/{_USER_ID}/{asset_id}/thumbnail.avif"),
    ]


def _make_uow(claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]], deleted_count: int = 0) -> AsyncMock:
    repo = AsyncMock(spec=MediaAssetCleanupRepositoryInterface)
    repo.claim_expired_temporary_batch.return_value = claimed
    repo.delete_claimed.return_value = deleted_count
    uow = AsyncMock(spec=UnitOfWorkInterface)
    uow.__aenter__.return_value = uow
    uow.media_asset_cleanup = repo
    return uow


def _make_storage() -> AsyncMock:
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.delete_prefix.return_value = None
    return storage


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_expired_assets_returns_zero_counts() -> None:
    uow = _make_uow(claimed=[])
    storage = _make_storage()
    usecase = CleanupExpiredTemporaryAssetsUseCase(uow=uow, storage=storage)

    result = await usecase.execute(CleanupExpiredTemporaryAssetsUseCaseRequest(batch_size=100))

    assert result.claimed_count == 0
    assert result.deleted_count == 0
    assert result.error_count == 0
    storage.delete_prefix.assert_not_called()


@pytest.mark.asyncio
async def test_claims_and_deletes_expired_assets() -> None:
    aid1, aid2 = _asset_id(), _asset_id()
    claimed = [
        (aid1, _storage_keys(aid1)),
        (aid2, _storage_keys(aid2)),
    ]
    uow = _make_uow(claimed=claimed, deleted_count=2)
    storage = _make_storage()
    usecase = CleanupExpiredTemporaryAssetsUseCase(uow=uow, storage=storage)

    result = await usecase.execute(CleanupExpiredTemporaryAssetsUseCaseRequest(batch_size=100))

    assert result.claimed_count == 2
    assert result.deleted_count == 2
    assert result.error_count == 0
    assert storage.delete_prefix.call_count == 2
    uow.media_asset_cleanup.delete_claimed.assert_awaited_once()


@pytest.mark.asyncio
async def test_storage_failure_keeps_asset_in_deleting_state() -> None:
    aid = _asset_id()
    claimed = [(aid, _storage_keys(aid))]
    uow = _make_uow(claimed=claimed, deleted_count=0)
    storage = _make_storage()
    storage.delete_prefix.side_effect = RuntimeError("S3 unavailable")
    usecase = CleanupExpiredTemporaryAssetsUseCase(uow=uow, storage=storage)

    result = await usecase.execute(CleanupExpiredTemporaryAssetsUseCaseRequest(batch_size=100))

    assert result.claimed_count == 1
    assert result.deleted_count == 0
    assert result.error_count == 1
    # delete_claimed must not be called when storage fails
    uow.media_asset_cleanup.delete_claimed.assert_not_awaited()


@pytest.mark.asyncio
async def test_partial_storage_failure_only_deletes_succeeded_assets() -> None:
    aid_ok = _asset_id()
    aid_fail = _asset_id()
    claimed = [
        (aid_ok, _storage_keys(aid_ok)),
        (aid_fail, _storage_keys(aid_fail)),
    ]
    uow = _make_uow(claimed=claimed, deleted_count=1)
    storage = _make_storage()

    call_count = 0

    async def delete_prefix_side_effect(prefix: MediaObjectPrefix) -> None:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("S3 error on second asset")

    storage.delete_prefix.side_effect = delete_prefix_side_effect
    usecase = CleanupExpiredTemporaryAssetsUseCase(uow=uow, storage=storage)

    result = await usecase.execute(CleanupExpiredTemporaryAssetsUseCaseRequest(batch_size=100))

    assert result.claimed_count == 2
    assert result.deleted_count == 1
    assert result.error_count == 1
    # delete_claimed called only with the successful asset
    called_ids = uow.media_asset_cleanup.delete_claimed.call_args[0][0]
    assert aid_ok in called_ids
    assert aid_fail not in called_ids


# ---------------------------------------------------------------------------
# _derive_asset_prefix helper
# ---------------------------------------------------------------------------


def test_derive_asset_prefix_returns_shared_prefix() -> None:
    aid = _asset_id()
    keys = _storage_keys(aid)
    prefix = _derive_asset_prefix(keys)
    assert prefix is not None
    from filomesa.domain.value_objects.media_object_key import MediaObjectPrefix

    assert isinstance(prefix, MediaObjectPrefix)
    prefix_wire = prefix.to_wire_value()
    assert str(aid) in prefix_wire
    assert prefix_wire.endswith("/")


def test_derive_asset_prefix_returns_none_for_empty_list() -> None:
    assert _derive_asset_prefix([]) is None


def test_derive_asset_prefix_returns_none_for_mismatched_prefixes() -> None:
    aid1, aid2 = _asset_id(), _asset_id()
    keys = [
        MediaObjectKey.parse(f"media/{_USER_ID}/{aid1}/original.avif"),
        MediaObjectKey.parse(f"media/{_USER_ID}/{aid2}/thumbnail.avif"),
    ]
    assert _derive_asset_prefix(keys) is None
