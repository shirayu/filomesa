"""Integration tests for media asset cleanup repository: orphan-tracking paths.

Split from test_media_asset_cleanup_repository.py to keep each file within the
backend test line-count limit; claim/delete-batch paths live in that file.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.chat_models import ChatSession
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.repositories.media_asset_cleanup import MediaAssetCleanupRepositoryImpl
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset
from tests.integration.test_media_asset_list_repository import _reference_asset_from_session


@pytest.mark.asyncio
async def test_mark_unreferenced_assets_empty_keys_returns_zero(db_session: AsyncSession) -> None:
    repository = MediaAssetCleanupRepositoryImpl(db_session)

    assert await repository.mark_unreferenced_assets([]) == 0


@pytest.mark.asyncio
async def test_mark_unreferenced_assets_skips_still_referenced_and_marks_orphaned(
    db_session: AsyncSession,
) -> None:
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
    orphaned_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="orphaned.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )

    session_id = uuid.uuid4()
    db_session.add(ChatSession(id=session_id, user_id=user_id, title="mark-unref", created_at=now, last_activity=now))
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=referenced_id, session_id=session_id)

    referenced_key = MediaObjectKey.parse(f"media/{user_id}/{referenced_id}/original")
    orphaned_key = MediaObjectKey.parse(f"media/{user_id}/{orphaned_id}/original")

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    # No matching storage keys resolves to zero.
    assert (
        await repository.mark_unreferenced_assets([MediaObjectKey.parse(f"media/{user_id}/{uuid.uuid4()}/original")])
        == 0
    )

    marked = await repository.mark_unreferenced_assets([referenced_key, orphaned_key])
    assert marked == 1

    referenced_asset = await db_session.get(MediaAssetModel, referenced_id)
    assert referenced_asset is not None
    assert referenced_asset.unreferenced_since is None

    orphaned_asset = await db_session.get(MediaAssetModel, orphaned_id)
    assert orphaned_asset is not None
    assert orphaned_asset.unreferenced_since is not None


@pytest.mark.asyncio
async def test_claim_orphan_assets_empty_ids_returns_empty(db_session: AsyncSession) -> None:
    repository = MediaAssetCleanupRepositoryImpl(db_session)

    assert await repository.claim_orphan_assets([], admission_now=datetime.now(UTC)) == []


@pytest.mark.asyncio
async def test_resolve_asset_ids_by_storage_keys(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    asset_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="resolve.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )
    key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original")

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    assert await repository.resolve_asset_ids_by_storage_keys([]) == []
    assert await repository.resolve_asset_ids_by_storage_keys([key]) == [asset_id]


@pytest.mark.asyncio
async def test_page_orphan_candidates_cursor_excludes_already_seen_ids(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    asset_ids: list[MediaAssetId] = []
    for i in range(3):
        asset_id = await insert_media_asset(
            db_session,
            user_id=user_id,
            purpose=MediaPurpose.VISION,
            filename=f"cand{i}.jpg",
            source_size=100,
            created_at=now,
            variant_sizes=(50,),
            state=MediaAssetState.PERSISTENT,
        )
        asset = await db_session.get(MediaAssetModel, asset_id)
        assert asset is not None
        asset.unreferenced_since = now - timedelta(hours=1)
        db_session.add(asset)
        asset_ids.append(asset_id)
    await db_session.flush()
    asset_ids.sort()

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    first_page = await repository.page_orphan_candidates(cursor=None, limit=2)
    assert [item.media_asset_id for item in first_page.items] == asset_ids[:2]
    assert first_page.next_cursor == asset_ids[1]

    second_page = await repository.page_orphan_candidates(cursor=first_page.next_cursor, limit=2)
    assert [item.media_asset_id for item in second_page.items] == asset_ids[2:]
    assert second_page.next_cursor is None


@pytest.mark.asyncio
async def test_reclaim_stale_orphan_claims_empty_and_reclaims_stale_batch(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    assert await repository.reclaim_stale_orphan_claims(stale_before=now, batch_size=10) == []

    stale_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="stale.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.DELETING,
    )
    asset = await db_session.get(MediaAssetModel, stale_id)
    assert asset is not None
    asset.orphan_cleanup_claimed_at = now - timedelta(hours=2)
    db_session.add(asset)
    await db_session.flush()

    reclaimed = await repository.reclaim_stale_orphan_claims(stale_before=now - timedelta(hours=1), batch_size=10)

    assert len(reclaimed) == 1
    reclaimed_id, reclaimed_keys = reclaimed[0]
    assert reclaimed_id == stale_id
    assert len(reclaimed_keys) == 1

    refreshed = await db_session.get(MediaAssetModel, stale_id)
    assert refreshed is not None
    assert refreshed.orphan_cleanup_claimed_at is not None
    assert refreshed.orphan_cleanup_claimed_at > now - timedelta(hours=1)
