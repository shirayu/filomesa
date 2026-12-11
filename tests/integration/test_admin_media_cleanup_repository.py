"""Integration tests for admin media cleanup SQL helpers."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaAssetSort,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.infrastructure.database.chat_models import ChatSession
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.repositories.admin_media_cleanup import claim_admin_assets, list_admin_assets
from filomesa.usecase.media.pagination_cursor import decode_offset_cursor
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset
from tests.integration.test_media_asset_list_repository import _reference_asset_from_session


@pytest.mark.asyncio
async def test_list_admin_assets_aggregates_references_and_pages(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    old_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="old.jpg",
        source_size=300,
        created_at=now - timedelta(minutes=3),
        variant_sizes=(100, 80),
    )
    middle_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="middle.pdf",
        source_size=200,
        created_at=now - timedelta(minutes=2),
        variant_sizes=(150,),
    )
    new_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="new.jpg",
        source_size=100,
        created_at=now - timedelta(minutes=1),
        variant_sizes=(40,),
    )
    session_id = uuid.uuid4()
    db_session.add(ChatSession(id=session_id, user_id=user_id, title="admin", created_at=now, last_activity=now))
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=old_id, session_id=session_id)

    first_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(limit=2, sort=AdminMediaAssetSort.CREATED_ASC),
    )
    second_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(
            limit=2,
            offset=decode_offset_cursor(first_page.next_cursor),
            sort=AdminMediaAssetSort.CREATED_ASC,
        ),
    )
    exact_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(media_asset_ids=(old_id, middle_id), limit=2, sort=AdminMediaAssetSort.CREATED_ASC),
    )

    assert [item.media_asset_id for item in first_page.items] == [old_id, middle_id]
    assert first_page.next_cursor == "offset:2"
    assert [item.media_asset_id for item in second_page.items] == [new_id]
    assert second_page.next_cursor is None
    assert exact_page.next_cursor is None

    old_item = first_page.items[0]
    assert old_item.owner_user_id == user_id
    assert old_item.reference_status is AdminMediaReferenceStatus.IN_USE
    assert old_item.stored_size_bytes == 180
    assert old_item.variants_count == 2
    assert old_item.referenced_session_count == 1


@pytest.mark.asyncio
async def test_list_admin_assets_filters_and_sorts(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    other_user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    small_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="small.jpg",
        source_size=10,
        created_at=now - timedelta(minutes=3),
        variant_sizes=(10,),
        state=MediaAssetState.PERSISTENT,
    )
    large_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="large.jpg",
        source_size=100,
        created_at=now - timedelta(minutes=2),
        variant_sizes=(60, 40),
        state=MediaAssetState.TEMPORARY,
        expires_at=now + timedelta(hours=1),
    )
    other_id = await insert_media_asset(
        db_session,
        user_id=other_user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="other.pdf",
        source_size=20,
        created_at=now - timedelta(minutes=1),
        variant_sizes=(20,),
        state=MediaAssetState.PERSISTENT,
    )
    session_id = uuid.uuid4()
    db_session.add(ChatSession(id=session_id, user_id=user_id, title="admin", created_at=now, last_activity=now))
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=small_id, session_id=session_id)

    owner_page = await list_admin_assets(db_session, AdminMediaAssetListFilters(owner_user_id=user_id, limit=10))
    state_page = await list_admin_assets(db_session, AdminMediaAssetListFilters(state=MediaAssetState.TEMPORARY))
    in_use_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(reference_status=AdminMediaReferenceStatus.IN_USE),
    )
    unreferenced_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(owner_user_id=user_id, reference_status=AdminMediaReferenceStatus.UNREFERENCED),
    )
    window_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(
            created_after=now - timedelta(minutes=4),
            created_before=now - timedelta(minutes=2),
            sort=AdminMediaAssetSort.CREATED_ASC,
        ),
    )
    size_desc_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(owner_user_id=user_id, sort=AdminMediaAssetSort.SIZE_DESC),
    )
    size_asc_page = await list_admin_assets(
        db_session,
        AdminMediaAssetListFilters(owner_user_id=user_id, sort=AdminMediaAssetSort.SIZE_ASC),
    )

    assert {item.media_asset_id for item in owner_page.items} == {small_id, large_id}
    assert [item.media_asset_id for item in state_page.items] == [large_id]
    assert [item.media_asset_id for item in in_use_page.items] == [small_id]
    assert [item.media_asset_id for item in unreferenced_page.items] == [large_id]
    assert [item.media_asset_id for item in window_page.items] == [small_id, large_id]
    assert [item.media_asset_id for item in size_desc_page.items] == [large_id, small_id]
    assert [item.media_asset_id for item in size_asc_page.items] == [small_id, large_id]
    assert other_id not in {item.media_asset_id for item in owner_page.items}


@pytest.mark.asyncio
async def test_claim_admin_assets_respects_reference_state_and_retry_branches(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    referenced_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="referenced.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )
    unreferenced_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="unreferenced.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(30, 20),
        state=MediaAssetState.PERSISTENT,
    )
    deleting_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="deleting.pdf",
        source_size=100,
        created_at=now,
        variant_sizes=(70,),
        state=MediaAssetState.DELETING,
    )
    session_id = uuid.uuid4()
    db_session.add(ChatSession(id=session_id, user_id=user_id, title="admin", created_at=now, last_activity=now))
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=referenced_id, session_id=session_id)
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=deleting_id, session_id=session_id)

    claimed = await claim_admin_assets(
        db_session,
        [referenced_id, unreferenced_id],
        states=[MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT],
        batch_limit=10,
        require_unreferenced=True,
    )
    empty = await claim_admin_assets(
        db_session,
        [deleting_id],
        states=[MediaAssetState.PERSISTENT],
        batch_limit=10,
        require_unreferenced=False,
    )
    retry = await claim_admin_assets(
        db_session,
        [referenced_id, unreferenced_id, deleting_id],
        states=[MediaAssetState.DELETING],
        batch_limit=10,
        require_unreferenced=False,
    )

    assert [item.media_asset_id for item in claimed] == [unreferenced_id]
    assert claimed[0].owner_user_id == user_id
    assert len(claimed[0].storage_keys) == 2
    unreferenced_asset = await db_session.get(MediaAssetModel, unreferenced_id)
    assert unreferenced_asset is not None
    assert unreferenced_asset.state is MediaAssetState.DELETING

    assert empty == []
    assert {item.media_asset_id for item in retry} == {unreferenced_id, deleting_id}
    deleting_asset = await db_session.get(MediaAssetModel, deleting_id)
    assert deleting_asset is not None
    assert deleting_asset.state is MediaAssetState.DELETING


@pytest.mark.asyncio
async def test_claim_admin_assets_honors_batch_limit(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    first_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="first.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )
    second_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="second.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )

    claimed = await claim_admin_assets(
        db_session,
        [first_id, second_id],
        states=[MediaAssetState.PERSISTENT],
        batch_limit=1,
        require_unreferenced=True,
    )

    assert len(claimed) == 1
    assert claimed[0].media_asset_id in {first_id, second_id}
