"""Integration tests for media asset cleanup repository: claim and delete paths.

Split from the original single file to keep each file within the backend test
line-count limit; orphan/unreferenced-tracking paths live in
test_media_asset_orphan_cleanup_repository.py.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.infrastructure.database.chat_models import ChatSession
from filomesa.infrastructure.database.media_models import (
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.repositories.media_asset_cleanup import MediaAssetCleanupRepositoryImpl
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset
from tests.integration.test_media_asset_list_repository import _reference_asset_from_session


@pytest.mark.asyncio
async def test_claim_expired_temporary_batch(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    expired_cutoff = now - timedelta(seconds=1)
    future_cutoff = now + timedelta(seconds=10)

    # 1. Expired TEMPORARY asset (should be claimed)
    expired_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="expired.jpg",
        source_size=100,
        created_at=now - timedelta(hours=1),
        variant_sizes=(50, 30),
        state=MediaAssetState.TEMPORARY,
        expires_at=expired_cutoff,
    )

    # 2. Non-expired TEMPORARY asset (should NOT be claimed)
    future_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="future.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50, 30),
        state=MediaAssetState.TEMPORARY,
        expires_at=future_cutoff,
    )

    # 3. PERSISTENT asset (should NOT be claimed)
    persistent_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="persistent.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50, 30),
        state=MediaAssetState.PERSISTENT,
        expires_at=None,
    )

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    # Claim batch
    claimed = await repository.claim_expired_temporary_batch(cutoff=now, batch_size=10)

    # Assertions
    assert len(claimed) == 1
    claimed_asset_id, claimed_keys = claimed[0]
    assert claimed_asset_id == expired_id
    assert len(claimed_keys) == 2

    # Check states in DB
    expired_asset = await db_session.get(MediaAssetModel, expired_id)
    assert expired_asset is not None
    assert expired_asset.state == MediaAssetState.DELETING
    assert expired_asset.expires_at is None

    future_asset = await db_session.get(MediaAssetModel, future_id)
    assert future_asset is not None
    assert future_asset.state == MediaAssetState.TEMPORARY
    assert future_asset.expires_at == future_cutoff

    persistent_asset = await db_session.get(MediaAssetModel, persistent_id)
    assert persistent_asset is not None
    assert persistent_asset.state == MediaAssetState.PERSISTENT

    # Empty result case
    empty_claimed = await repository.claim_expired_temporary_batch(cutoff=now - timedelta(days=1), batch_size=10)
    assert empty_claimed == []


@pytest.mark.asyncio
async def test_delete_claimed(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    # 1. DELETING asset (should be deleted)
    deleting_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="deleting.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.DELETING,
    )

    # 2. PERSISTENT asset (should NOT be deleted)
    persistent_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="persistent.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    # Empty list input
    assert await repository.delete_claimed([]) == 0

    # Non-existent assets or non-deleting assets
    assert await repository.delete_claimed([persistent_id, uuid.uuid4()]) == 0

    # Delete deleting asset
    deleted_count = await repository.delete_claimed([deleting_id, persistent_id])
    assert deleted_count == 1

    # Verify database state
    # Deleting asset and its variants must be removed
    res_asset = await db_session.get(MediaAssetModel, deleting_id)
    assert res_asset is None

    variants_res = await db_session.execute(
        select(MediaVariantModel).where(MediaVariantModel.media_asset_id == deleting_id)
    )
    assert len(variants_res.scalars().all()) == 0

    # Persistent asset must still exist
    res_persistent = await db_session.get(MediaAssetModel, persistent_id)
    assert res_persistent is not None


@pytest.mark.asyncio
async def test_claim_owned_asset(db_session: AsyncSession) -> None:
    user_id_1 = await create_test_user(db_session)
    user_id_2 = await create_test_user(db_session)
    now = datetime.now(UTC)

    temporary_id = await insert_media_asset(
        db_session,
        user_id=user_id_1,
        purpose=MediaPurpose.VISION,
        filename="temp.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.TEMPORARY,
        expires_at=now + timedelta(hours=1),
    )

    persistent_id = await insert_media_asset(
        db_session,
        user_id=user_id_1,
        purpose=MediaPurpose.VISION,
        filename="pers.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    # 1. Other owner (should return None)
    assert await repository.claim_owned_asset(user_id_2, temporary_id, temporary_only=False) is None

    # 2. temporary_only=True on PERSISTENT asset (should return None)
    assert await repository.claim_owned_asset(user_id_1, persistent_id, temporary_only=True) is None

    # 3. temporary_only=False on PERSISTENT asset (should succeed)
    keys = await repository.claim_owned_asset(user_id_1, persistent_id, temporary_only=False)
    assert keys is not None
    assert len(keys) == 1

    persistent_asset = await db_session.get(MediaAssetModel, persistent_id)
    assert persistent_asset is not None
    assert persistent_asset.state == MediaAssetState.DELETING
    assert persistent_asset.expires_at is None

    # 4. temporary_only=True on TEMPORARY asset (should succeed)
    keys = await repository.claim_owned_asset(user_id_1, temporary_id, temporary_only=True)
    assert keys is not None
    assert len(keys) == 1

    temporary_asset = await db_session.get(MediaAssetModel, temporary_id)
    assert temporary_asset is not None
    assert temporary_asset.state == MediaAssetState.DELETING

    # 5. Non-existent asset
    assert await repository.claim_owned_asset(user_id_1, uuid.uuid4(), temporary_only=False) is None


@pytest.mark.asyncio
async def test_claim_user_cleanup_batch(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    other_user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    # 1. Expired TEMPORARY asset
    expired_temp_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="expired_temp.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.TEMPORARY,
        expires_at=now - timedelta(seconds=1),
    )

    # 2. Future TEMPORARY asset (not asserted directly by ID, but inserted to check batching/filters)
    await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="future_temp.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.TEMPORARY,
        expires_at=now + timedelta(seconds=10),
    )

    # 3. Orphaned PERSISTENT asset (no chat references)
    orphaned_pers_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="orphaned_pers.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )

    # 4. Referenced PERSISTENT asset
    referenced_pers_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="ref_pers.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )

    # Create session and reference referencing_pers_id
    session_id = uuid.uuid4()
    db_session.add(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="test_session",
            created_at=now,
            last_activity=now,
        )
    )
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=referenced_pers_id, session_id=session_id)

    # 5. Other user's expired asset
    other_expired_id = await insert_media_asset(
        db_session,
        user_id=other_user_id,
        purpose=MediaPurpose.VISION,
        filename="other_expired.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.TEMPORARY,
        expires_at=now - timedelta(seconds=1),
    )

    repository = MediaAssetCleanupRepositoryImpl(db_session)

    # Case A: delete_orphaned=False, delete_expired_temporary=False
    res = await repository.claim_user_cleanup_batch(
        user_id,
        delete_orphaned=False,
        delete_expired_temporary=False,
        cutoff=now,
        limit=10,
    )
    assert res == []

    # Case B: delete_expired_temporary=True only
    res = await repository.claim_user_cleanup_batch(
        user_id,
        delete_orphaned=False,
        delete_expired_temporary=True,
        cutoff=now,
        limit=10,
    )
    assert len(res) == 1
    assert res[0][0] == expired_temp_id

    # Reset expired_temp_id state back to TEMPORARY for next tests
    expired_asset = await db_session.get(MediaAssetModel, expired_temp_id)
    assert expired_asset is not None
    expired_asset.state = MediaAssetState.TEMPORARY
    expired_asset.expires_at = now - timedelta(seconds=1)
    db_session.add(expired_asset)
    await db_session.flush()

    # Case C: delete_orphaned=True only
    res = await repository.claim_user_cleanup_batch(
        user_id,
        delete_orphaned=True,
        delete_expired_temporary=False,
        cutoff=now,
        limit=10,
    )
    assert len(res) == 1
    assert res[0][0] == orphaned_pers_id

    # Reset orphaned_pers_id state back to PERSISTENT
    orphaned_asset = await db_session.get(MediaAssetModel, orphaned_pers_id)
    assert orphaned_asset is not None
    orphaned_asset.state = MediaAssetState.PERSISTENT
    db_session.add(orphaned_asset)
    await db_session.flush()

    # Case D: Both True
    res = await repository.claim_user_cleanup_batch(
        user_id,
        delete_orphaned=True,
        delete_expired_temporary=True,
        cutoff=now,
        limit=10,
    )
    claimed_ids = {item[0] for item in res}
    assert claimed_ids == {expired_temp_id, orphaned_pers_id}

    # Verify other_user_id is not affected
    other_asset = await db_session.get(MediaAssetModel, other_expired_id)
    assert other_asset is not None
    assert other_asset.state == MediaAssetState.TEMPORARY

    # Case E: conditions present but no asset matches (other_user_id has no orphaned assets)
    res = await repository.claim_user_cleanup_batch(
        other_user_id,
        delete_orphaned=True,
        delete_expired_temporary=False,
        cutoff=now,
        limit=10,
    )
    assert res == []
