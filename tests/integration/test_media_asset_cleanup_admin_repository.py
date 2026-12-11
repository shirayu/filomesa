"""Integration tests for admin methods on media asset cleanup repository."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.infrastructure.database.chat_models import ChatSession
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.repositories.media_asset_cleanup import MediaAssetCleanupRepositoryImpl
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset
from tests.integration.test_media_asset_list_repository import _reference_asset_from_session


@pytest.mark.asyncio
async def test_list_admin_assets_smoke(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    asset_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="admin.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )
    repository = MediaAssetCleanupRepositoryImpl(db_session)

    page = await repository.list_admin_assets(AdminMediaAssetListFilters(owner_user_id=user_id))

    assert [item.media_asset_id for item in page.items] == [asset_id]
    assert page.items[0].reference_status is AdminMediaReferenceStatus.UNREFERENCED
    assert page.next_cursor is None


@pytest.mark.asyncio
async def test_claim_admin_assets_for_delete_empty_and_non_empty(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    unreferenced_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="unreferenced.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
        state=MediaAssetState.PERSISTENT,
    )
    referenced_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="referenced.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(60,),
        state=MediaAssetState.PERSISTENT,
    )
    session_id = uuid.uuid4()
    db_session.add(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="admin",
            created_at=now,
            last_activity=now,
        )
    )
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=referenced_id, session_id=session_id)
    repository = MediaAssetCleanupRepositoryImpl(db_session)

    assert await repository.claim_admin_assets_for_delete([], batch_limit=10) == []
    claimed = await repository.claim_admin_assets_for_delete([referenced_id, unreferenced_id], batch_limit=10)

    assert [item.media_asset_id for item in claimed] == [unreferenced_id]
    assert len(claimed[0].storage_keys) == 1
    unreferenced_asset = await db_session.get(MediaAssetModel, unreferenced_id)
    assert unreferenced_asset is not None
    assert unreferenced_asset.state is MediaAssetState.DELETING
    referenced_asset = await db_session.get(MediaAssetModel, referenced_id)
    assert referenced_asset is not None
    assert referenced_asset.state is MediaAssetState.PERSISTENT


@pytest.mark.asyncio
async def test_claim_admin_deleting_assets_empty_and_retry_referenced(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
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
    persistent_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.DOCUMENT,
        filename="persistent.pdf",
        source_size=100,
        created_at=now,
        variant_sizes=(80,),
        state=MediaAssetState.PERSISTENT,
    )
    session_id = uuid.uuid4()
    db_session.add(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="admin",
            created_at=now,
            last_activity=now,
        )
    )
    await db_session.flush()
    await _reference_asset_from_session(db_session, user_id=user_id, asset_id=deleting_id, session_id=session_id)
    repository = MediaAssetCleanupRepositoryImpl(db_session)

    assert await repository.claim_admin_deleting_assets([], batch_limit=10) == []
    claimed = await repository.claim_admin_deleting_assets([deleting_id, persistent_id], batch_limit=10)

    assert [item.media_asset_id for item in claimed] == [deleting_id]
    assert len(claimed[0].storage_keys) == 1
    deleting_asset = await db_session.get(MediaAssetModel, deleting_id)
    assert deleting_asset is not None
    assert deleting_asset.state is MediaAssetState.DELETING
