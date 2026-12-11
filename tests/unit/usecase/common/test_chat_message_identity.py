"""Tests for deleted-source continuation replay identity verification."""

import uuid

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.common.chat_message_identity import (
    build_source_delete_replay_snapshot,
    ensure_deleted_source_continuation_identity,
)
from tests.unit.stubs.message_factory import make_assistant_message, make_user_message


def test_build_source_delete_replay_snapshot_rejects_source_without_id() -> None:
    """A snapshot can only be recorded once the source message is persisted and has an id."""
    unpersisted_source = make_user_message("Original question", message_id=None)
    continuation = make_assistant_message("Continuation reply")

    with pytest.raises(AppException) as exc_info:
        build_source_delete_replay_snapshot(
            source_message=unpersisted_source,
            continuation_parts=continuation.parts,
            continuation_parent_chat_message_id=continuation.parent_chat_message_id,
            continuation_generation_request=continuation.generation_request,
            continuation_generation_result=continuation.generation_result,
            continuation_generation_telemetry=continuation.generation_telemetry,
            edited_content=None,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_ensure_deleted_source_continuation_identity_rejects_edited_content_mismatch() -> None:
    """Replay proof must include the edited_content it was recorded with, not just the marker id."""
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    source_message_id = uuid.uuid4()

    source_message = make_user_message("Original question", message_id=source_message_id)
    continuation = make_assistant_message(
        "Continuation reply", message_id=message_id, session_id=session_id, user_id=user_id
    )
    snapshot = build_source_delete_replay_snapshot(
        source_message=source_message,
        continuation_parts=continuation.parts,
        continuation_parent_chat_message_id=continuation.parent_chat_message_id,
        continuation_generation_request=continuation.generation_request,
        continuation_generation_result=continuation.generation_result,
        continuation_generation_telemetry=continuation.generation_telemetry,
        edited_content="edited at first success",
    )
    existing_message = continuation.model_copy(
        update={
            "role": MessageRole.ASSISTANT,
            "deleted_source_message_id": source_message_id,
            "deleted_source_replay_snapshot": snapshot,
        }
    )

    with pytest.raises(AppException) as exc_info:
        ensure_deleted_source_continuation_identity(
            existing_message,
            session_id=session_id,
            user_id=user_id,
            message_id=message_id,
            deleted_source_message_id=source_message_id,
            edited_content="a different edit this retry",
            mismatch_message="assistant_message_id is already used in this session.",
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
