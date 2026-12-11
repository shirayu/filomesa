"""Round-trip tests for the delete-source replay identity snapshot on chat messages."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.content_part_operations import semantic_content_parts
from filomesa.domain.value_objects.generation_record import GenerationTelemetry
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.source_delete_replay import (
    SourceDeleteContinuationReplaySnapshot,
    SourceDeleteReplayEffectiveSourceIdentity,
    SourceDeleteReplayMessageIdentity,
)
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.parametrize("edited_content", [None, "Edited prefix"])
@pytest.mark.asyncio
async def test_message_deleted_source_replay_snapshot_round_trip(
    db_session: AsyncSession,
    edited_content: str | None,
) -> None:
    """The delete-source replay snapshot must survive a save/load round-trip unchanged."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Test session", created_at=now, last_activity=now)
    )

    parent_message_id = uuid.uuid4()
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            parent_message_id,
            session_id,
            user_id,
            role=DomainMessageRole.USER,
            content="Parent message",
            created_at=now,
        ),
    )

    deleted_source_id = uuid.uuid4()
    continuation_message_id = uuid.uuid4()
    effective_prefix = edited_content if edited_content is not None else "Original prefix"
    continuation_msg = build_test_message(
        continuation_message_id,
        session_id,
        user_id,
        role=DomainMessageRole.ASSISTANT,
        content=f"{effective_prefix} suffix",
        created_at=now,
        model="gpt-4",
        total_tokens=20,
    )
    continuation_telemetry = GenerationTelemetry(time_to_first_token_ms=12)
    continuation_msg.generation_telemetry = continuation_telemetry
    snapshot = SourceDeleteContinuationReplaySnapshot(
        source_message_id=deleted_source_id,
        source=SourceDeleteReplayMessageIdentity(
            role=DomainMessageRole.ASSISTANT,
            parent_chat_message_id=parent_message_id,
            semantic_parts=semantic_content_parts([TextPart(type=ContentPartType.TEXT, text="Original prefix")]),
            generation_request=continuation_msg.generation_request,
            generation_result=continuation_msg.generation_result,
        ),
        effective_source=SourceDeleteReplayEffectiveSourceIdentity(edited_content=edited_content),
        continuation=SourceDeleteReplayMessageIdentity(
            role=DomainMessageRole.ASSISTANT,
            parent_chat_message_id=parent_message_id,
            semantic_parts=semantic_content_parts(continuation_msg.parts),
            generation_request=continuation_msg.generation_request,
            generation_result=continuation_msg.generation_result,
            generation_telemetry=continuation_telemetry,
        ),
    )
    continuation_msg.deleted_source_message_id = deleted_source_id
    continuation_msg.deleted_source_replay_snapshot = snapshot
    continuation_msg.parent_chat_message_id = parent_message_id

    saved = await message_repo.add_session_message(session_id, continuation_msg)
    assert saved.deleted_source_replay_snapshot == snapshot

    retrieved = await message_repo.get_message_by_id(continuation_message_id)
    assert retrieved is not None
    assert retrieved.deleted_source_message_id == deleted_source_id
    assert retrieved.deleted_source_replay_snapshot == snapshot
    # Semantic parts round-trip must stay comparable with a fresh dump of the loaded parts.
    assert retrieved.deleted_source_replay_snapshot is not None
    assert retrieved.deleted_source_replay_snapshot.continuation.semantic_parts == semantic_content_parts(
        retrieved.parts
    )
