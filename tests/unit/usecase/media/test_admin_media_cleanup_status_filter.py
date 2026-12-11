"""Unit tests for admin media list cleanup_status projection and scan-to-fill filter."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.repositories.media_asset_cleanup_repository import AdminMediaCleanupStatus
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, SystemMediaCleanupPolicy
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.media.admin_media import AdminMediaUseCase
from filomesa.usecase.media.admin_media_models import AdminMediaAssetListRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.media.test_admin_media import FakeStorage, _asset


@pytest.mark.asyncio
async def test_list_assets_computes_cleanup_status_from_policy_and_unreferenced_since() -> None:
    owner_id = uuid.uuid4()
    uow = StubUnitOfWork()
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
    )
    media_repo = uow.media_asset
    waiting_asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    not_scheduled_asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    await media_repo.create(waiting_asset)
    await media_repo.create(not_scheduled_asset)
    media_repo.unreferenced_since_by_id[waiting_asset.id] = datetime.now(UTC) - timedelta(hours=1)
    usecase = AdminMediaUseCase(uow=uow, storage=FakeStorage(pages=[]), claim_retry_seconds=900)

    result = await usecase.list_assets(AdminMediaAssetListRequest(owner_user_id=owner_id))

    statuses = {item.media_asset_id: item.cleanup_status for item in result.items}
    assert statuses[waiting_asset.id] == AdminMediaCleanupStatus.ELIGIBLE
    assert statuses[not_scheduled_asset.id] == AdminMediaCleanupStatus.NOT_SCHEDULED


@pytest.mark.asyncio
async def test_list_assets_cleanup_status_filter_scans_to_fill_across_underlying_pages() -> None:
    owner_id = uuid.uuid4()
    uow = StubUnitOfWork()
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
    )
    media_repo = uow.media_asset
    base_time = datetime.now(UTC)

    # First underlying page (sorted created_desc): 2 non-matching not_scheduled assets.
    non_matching_ids: list[uuid.UUID] = []
    for index in range(2):
        asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
        asset.created_at = base_time - timedelta(seconds=index)
        await media_repo.create(asset)
        non_matching_ids.append(asset.id)

    # Second underlying page: 3 matching eligible assets.
    matching_ids: list[uuid.UUID] = []
    for index in range(3):
        asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
        asset.created_at = base_time - timedelta(seconds=10 + index)
        await media_repo.create(asset)
        media_repo.unreferenced_since_by_id[asset.id] = base_time - timedelta(hours=1)
        matching_ids.append(asset.id)

    usecase = AdminMediaUseCase(uow=uow, storage=FakeStorage(pages=[]), claim_retry_seconds=900)

    first_call = await usecase.list_assets(
        AdminMediaAssetListRequest(
            owner_user_id=owner_id,
            cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
            limit=2,
        )
    )

    assert len(first_call.items) == 2
    assert all(item.cleanup_status == AdminMediaCleanupStatus.ELIGIBLE for item in first_call.items)
    assert {item.media_asset_id for item in first_call.items}.issubset(set(matching_ids))
    assert first_call.next_cursor is not None

    second_call = await usecase.list_assets(
        AdminMediaAssetListRequest(
            owner_user_id=owner_id,
            cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
            limit=2,
            cursor=first_call.next_cursor,
        )
    )

    combined_ids = {item.media_asset_id for item in first_call.items} | {
        item.media_asset_id for item in second_call.items
    }
    assert combined_ids == set(matching_ids)
    assert len(second_call.items) >= 1
    assert all(item.media_asset_id not in {i.media_asset_id for i in first_call.items} for item in second_call.items)


@pytest.mark.asyncio
async def test_list_assets_cleanup_status_filter_never_drops_surplus_matches_within_one_underlying_page() -> None:
    """A single underlying page holding more matches than the requested limit must not lose any."""
    owner_id = uuid.uuid4()
    uow = StubUnitOfWork()
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
    )
    media_repo = uow.media_asset
    base_time = datetime.now(UTC)

    # One underlying page (limit=3) holds 3 matching eligible assets, all in the
    # same page: a limit=2 request must still surface all 3 across two calls,
    # never silently dropping the row that overflowed the first call's quota.
    matching_ids: list[uuid.UUID] = []
    for index in range(3):
        asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
        asset.created_at = base_time - timedelta(seconds=index)
        await media_repo.create(asset)
        media_repo.unreferenced_since_by_id[asset.id] = base_time - timedelta(hours=1)
        matching_ids.append(asset.id)

    usecase = AdminMediaUseCase(uow=uow, storage=FakeStorage(pages=[]), claim_retry_seconds=900)

    first_call = await usecase.list_assets(
        AdminMediaAssetListRequest(
            owner_user_id=owner_id,
            cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
            limit=2,
        )
    )

    assert len(first_call.items) == 2
    assert first_call.next_cursor is not None

    second_call = await usecase.list_assets(
        AdminMediaAssetListRequest(
            owner_user_id=owner_id,
            cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
            limit=2,
            cursor=first_call.next_cursor,
        )
    )

    assert len(second_call.items) == 1
    assert second_call.next_cursor is None
    combined_ids = {item.media_asset_id for item in first_call.items} | {
        item.media_asset_id for item in second_call.items
    }
    assert combined_ids == set(matching_ids)
