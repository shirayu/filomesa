"""Integration tests for the persisted media orphaning producer."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.media_asset import MediaPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatSession
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
)
from filomesa.infrastructure.database.models import ChatMessage
from filomesa.infrastructure.database.repositories.media_asset_cleanup import MediaAssetCleanupRepositoryImpl
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset


@pytest.mark.asyncio
async def test_mark_unreferenced_assets_records_only_assets_without_message_links(
    db_session: AsyncSession,
) -> None:
    """Record the database orphaning time without changing shared assets."""
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    linked_message_id = uuid.uuid4()
    db_session.add(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="media references",
            created_at=now,
            last_activity=now,
        )
    )
    await db_session.flush()
    db_session.add(
        ChatMessage(
            id=linked_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[],
            text_content="",
            created_at=now,
        )
    )
    orphan_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="orphan.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50, 30, 20),
    )
    shared_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="shared.jpg",
        source_size=100,
        created_at=now,
        variant_sizes=(50,),
    )
    db_session.add(
        ChatMessageMediaAssetModel(
            chat_message_id=linked_message_id,
            part_id=uuid.uuid4(),
            media_asset_id=shared_id,
        )
    )
    await db_session.flush()

    repository = MediaAssetCleanupRepositoryImpl(db_session)
    keys = [
        MediaObjectKey.parse(f"media/{user_id}/{orphan_id}/original"),
        MediaObjectKey.parse(f"media/{user_id}/{shared_id}/original"),
    ]

    assert await repository.mark_unreferenced_assets(keys) == 1

    orphan = await db_session.get(MediaAssetModel, orphan_id)
    shared = await db_session.get(MediaAssetModel, shared_id)
    assert orphan is not None
    assert orphan.unreferenced_since is not None
    assert orphan.unreferenced_since.tzinfo is not None
    assert shared is not None
    assert shared.unreferenced_since is None

    orphan_timestamp = orphan.unreferenced_since
    assert orphan_timestamp is not None
    assert await repository.mark_unreferenced_assets(keys) == 0
    assert orphan.unreferenced_since == orphan_timestamp


@pytest.mark.asyncio
async def test_mark_unreferenced_assets_rolls_back_without_persisting_timestamp(
    db_session: AsyncSession,
) -> None:
    """A rolled-back producer command leaves the asset row unchanged."""
    user_id = await create_test_user(db_session)
    asset_id = await insert_media_asset(
        db_session,
        user_id=user_id,
        purpose=MediaPurpose.VISION,
        filename="rollback.jpg",
        source_size=100,
        created_at=datetime.now(UTC),
        variant_sizes=(50,),
    )
    repository = MediaAssetCleanupRepositoryImpl(db_session)
    key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original")
    nested_transaction = await db_session.begin_nested()
    assert await repository.mark_unreferenced_assets([key]) == 1
    await nested_transaction.rollback()

    asset = await db_session.get(MediaAssetModel, asset_id)
    assert asset is not None
    assert asset.unreferenced_since is None
