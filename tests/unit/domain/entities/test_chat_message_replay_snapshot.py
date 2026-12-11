"""Tests for the ChatMessage delete-source replay snapshot invariants."""

import uuid

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.content_part_operations import semantic_content_parts
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.source_delete_replay import (
    SourceDeleteContinuationReplaySnapshot,
    SourceDeleteReplayEffectiveSourceIdentity,
    SourceDeleteReplayMessageIdentity,
)


def _identity(text: str) -> SourceDeleteReplayMessageIdentity:
    return SourceDeleteReplayMessageIdentity(
        role=MessageRole.ASSISTANT,
        semantic_parts=semantic_content_parts([TextPart(type=ContentPartType.TEXT, text=text)]),
    )


def _snapshot(source_message_id: uuid.UUID) -> SourceDeleteContinuationReplaySnapshot:
    return SourceDeleteContinuationReplaySnapshot(
        source_message_id=source_message_id,
        source=_identity("Original prefix"),
        effective_source=SourceDeleteReplayEffectiveSourceIdentity(edited_content=None),
        continuation=_identity("Original prefix suffix"),
    )


def test_snapshot_requires_matching_deleted_source_marker() -> None:
    source_message_id = uuid.uuid4()
    with pytest.raises(AppException) as exc_info:
        ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.ASSISTANT,
            parts=[TextPart(type=ContentPartType.TEXT, text="Original prefix suffix")],
            deleted_source_message_id=uuid.uuid4(),
            deleted_source_replay_snapshot=_snapshot(source_message_id),
        )
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_snapshot_requires_assistant_role() -> None:
    source_message_id = uuid.uuid4()
    with pytest.raises(AppException) as exc_info:
        ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Original prefix suffix")],
            deleted_source_message_id=source_message_id,
            deleted_source_replay_snapshot=_snapshot(source_message_id),
        )
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_snapshot_with_matching_marker_is_accepted() -> None:
    source_message_id = uuid.uuid4()
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="Original prefix suffix")],
        deleted_source_message_id=source_message_id,
        deleted_source_replay_snapshot=_snapshot(source_message_id),
    )
    assert message.deleted_source_replay_snapshot is not None
    assert message.deleted_source_replay_snapshot.source_message_id == source_message_id


def test_snapshot_requires_matching_continuation_identity() -> None:
    source_message_id = uuid.uuid4()
    with pytest.raises(AppException) as exc_info:
        ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.ASSISTANT,
            parts=[TextPart(type=ContentPartType.TEXT, text="Different continuation")],
            deleted_source_message_id=source_message_id,
            deleted_source_replay_snapshot=_snapshot(source_message_id),
        )
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_snapshot_semantic_text_joins_text_bearing_parts_only() -> None:
    identity = SourceDeleteReplayMessageIdentity(
        role=MessageRole.ASSISTANT,
        semantic_parts=[
            {"type": "reasoning", "thinking": "hidden"},
            {"type": "text", "text": "Original prefix"},
        ],
    )
    assert identity.semantic_text() == "Original prefix"
