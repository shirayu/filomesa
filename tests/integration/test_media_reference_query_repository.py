"""Tests for media reference query repository."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
)
from filomesa.infrastructure.database.models import ChatMessage, ChatSession
from filomesa.infrastructure.database.repositories.media_reference import MediaReferenceQueryRepositoryImpl
from tests.integration.conftest import create_test_user


async def _insert_session(db_session: AsyncSession, user_id: uuid.UUID) -> uuid.UUID:
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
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
    return session_id


@pytest.mark.asyncio
async def test_find_media_references_returns_sessions_and_messages_for_asset(
    db_session: AsyncSession,
) -> None:
    user_id = await create_test_user(db_session)
    other_user_id = await create_test_user(db_session)
    asset_id = uuid.uuid4()
    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            source_size_bytes=10,
            created_at=datetime.now(UTC),
            expires_at=None,
        )
    )
    session_id = await _insert_session(db_session, user_id)
    other_session_id = await _insert_session(db_session, other_user_id)

    older_message_id = uuid.uuid4()
    db_session.add(
        ChatMessage(
            id=older_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[],
            text_content="",
            created_at=datetime(2024, 1, 1, tzinfo=UTC),
        )
    )
    newer_message_id = uuid.uuid4()
    db_session.add(
        ChatMessage(
            id=newer_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            text_content="",
            created_at=datetime(2024, 6, 1, tzinfo=UTC),
        )
    )
    other_user_message_id = uuid.uuid4()
    db_session.add(
        ChatMessage(
            id=other_user_message_id,
            session_id=other_session_id,
            user_id=other_user_id,
            role=MessageRole.USER,
            parts=[],
            text_content="",
            created_at=datetime.now(UTC),
        )
    )
    await db_session.flush()

    db_session.add(
        ChatMessageMediaAssetModel(chat_message_id=older_message_id, part_id=uuid.uuid4(), media_asset_id=asset_id)
    )
    db_session.add(
        ChatMessageMediaAssetModel(chat_message_id=newer_message_id, part_id=uuid.uuid4(), media_asset_id=asset_id)
    )
    await db_session.flush()

    repo = MediaReferenceQueryRepositoryImpl(db_session)
    references = await repo.find_media_references(user_id, asset_id)

    assert [reference.message_id for reference in references] == [newer_message_id, older_message_id]
    assert all(reference.session_id == session_id for reference in references)
    assert all(reference.session_title == "media references" for reference in references)

    assert await repo.find_media_references(other_user_id, asset_id) == []


@pytest.mark.asyncio
async def test_find_media_references_requires_session_ownership_match(
    db_session: AsyncSession,
) -> None:
    """A ChatMessage.user_id match alone must not be sufficient; the owning
    ChatSession must also belong to the requesting user."""
    user_id = await create_test_user(db_session)
    other_user_id = await create_test_user(db_session)
    asset_id = uuid.uuid4()
    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            source_size_bytes=10,
            created_at=datetime.now(UTC),
            expires_at=None,
        )
    )
    # Session owned by other_user_id, but the message row is stamped with user_id
    # (simulating a data inconsistency rather than a normal creation path).
    other_session_id = await _insert_session(db_session, other_user_id)
    mismatched_message_id = uuid.uuid4()
    db_session.add(
        ChatMessage(
            id=mismatched_message_id,
            session_id=other_session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[],
            text_content="",
            created_at=datetime.now(UTC),
        )
    )
    await db_session.flush()
    db_session.add(
        ChatMessageMediaAssetModel(chat_message_id=mismatched_message_id, part_id=uuid.uuid4(), media_asset_id=asset_id)
    )
    await db_session.flush()

    repo = MediaReferenceQueryRepositoryImpl(db_session)

    assert await repo.find_media_references(user_id, asset_id) == []
