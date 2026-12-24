"""Persisted chat message identity helpers."""

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.content_part_operations import semantic_content_parts
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.source_delete_replay import (
    SourceDeleteContinuationReplaySnapshot,
    SourceDeleteReplayEffectiveSourceIdentity,
    SourceDeleteReplayMessageIdentity,
)


def _message_identity_matches(
    message: ChatMessage,
    *,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
) -> bool:
    return message.id == message_id and message.session_id == session_id and message.user_id == user_id


def _is_same_generation_result(existing: GenerationResult | None, candidate: GenerationResult | None) -> bool:
    """Compare results by what happened; the stored failure source stays authoritative on a replay."""
    if existing is None or candidate is None or existing.failure is None:
        return existing == candidate
    return existing == candidate.with_failure_source(existing.failure.source)


def is_same_persisted_message_payload(
    existing_message: ChatMessage,
    candidate_message: ChatMessage,
    *,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
) -> bool:
    """Return whether an existing message is an idempotent retry of the candidate.

    This helper intentionally ignores ``created_at``: retry callers may rebuild
    transient timestamps while preserving the persisted semantic payload.
    """
    return (
        _message_identity_matches(
            existing_message,
            session_id=session_id,
            user_id=user_id,
            message_id=message_id,
        )
        and existing_message.role == candidate_message.role
        and semantic_content_parts(existing_message.parts) == semantic_content_parts(candidate_message.parts)
        and existing_message.parent_chat_message_id == candidate_message.parent_chat_message_id
        and existing_message.continuation_source_message_id == candidate_message.continuation_source_message_id
        and existing_message.deleted_source_message_id == candidate_message.deleted_source_message_id
        and existing_message.deleted_source_replay_snapshot == candidate_message.deleted_source_replay_snapshot
        and existing_message.edited_source_message_id == candidate_message.edited_source_message_id
        and existing_message.generation_request == candidate_message.generation_request
        and _is_same_generation_result(existing_message.generation_result, candidate_message.generation_result)
        and existing_message.generation_telemetry == candidate_message.generation_telemetry
    )


def ensure_same_persisted_message_payload(
    existing_message: ChatMessage,
    candidate_message: ChatMessage,
    *,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
    mismatch_message: str,
) -> ChatMessage:
    """Return an existing message only when the persisted payload is identical."""
    if not is_same_persisted_message_payload(
        existing_message,
        candidate_message,
        session_id=session_id,
        user_id=user_id,
        message_id=message_id,
    ):
        raise AppException(ValidationErrorCode.FIELD_INVALID, mismatch_message)
    return existing_message


def build_source_delete_replay_snapshot(
    *,
    source_message: ChatMessage,
    continuation_parts: list[ContentPart],
    continuation_parent_chat_message_id: MessageId | None,
    continuation_generation_request: GenerationRequestSnapshot | None,
    continuation_generation_result: GenerationResult | None,
    continuation_generation_telemetry: GenerationTelemetry | None,
    edited_content: str | None,
) -> SourceDeleteContinuationReplaySnapshot:
    """Record the deleted source and continuation result identities at first success."""
    if source_message.id is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Continuation source message has no ID")
    return SourceDeleteContinuationReplaySnapshot(
        source_message_id=source_message.id,
        source=SourceDeleteReplayMessageIdentity(
            role=source_message.role,
            parent_chat_message_id=source_message.parent_chat_message_id,
            semantic_parts=semantic_content_parts(source_message.parts),
            generation_request=source_message.generation_request,
            generation_result=source_message.generation_result,
            generation_telemetry=source_message.generation_telemetry,
        ),
        effective_source=SourceDeleteReplayEffectiveSourceIdentity(edited_content=edited_content),
        continuation=SourceDeleteReplayMessageIdentity(
            role=MessageRole.ASSISTANT,
            parent_chat_message_id=continuation_parent_chat_message_id,
            semantic_parts=semantic_content_parts(continuation_parts),
            generation_request=continuation_generation_request,
            generation_result=continuation_generation_result,
            generation_telemetry=continuation_generation_telemetry,
        ),
    )


def _replay_snapshot_matches_existing(
    snapshot: SourceDeleteContinuationReplaySnapshot,
    existing_message: ChatMessage,
    *,
    deleted_source_message_id: MessageId,
    edited_content: str | None,
) -> bool:
    if snapshot.effective_source.edited_content != edited_content:
        return False
    continuation_prefix = snapshot.effective_source.semantic_text(snapshot.source)
    return (
        snapshot.source_message_id == deleted_source_message_id
        and snapshot.source.role == MessageRole.ASSISTANT
        and snapshot.source.parent_chat_message_id == existing_message.parent_chat_message_id
        and snapshot.continuation.role == existing_message.role
        and snapshot.continuation.parent_chat_message_id == existing_message.parent_chat_message_id
        and snapshot.continuation.semantic_parts == semantic_content_parts(existing_message.parts)
        and snapshot.continuation.generation_request == existing_message.generation_request
        and snapshot.continuation.generation_result == existing_message.generation_result
        and snapshot.continuation.generation_telemetry == existing_message.generation_telemetry
        and existing_message.text_content.startswith(continuation_prefix)
    )


def ensure_deleted_source_continuation_identity(
    existing_message: ChatMessage,
    *,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
    deleted_source_message_id: MessageId,
    edited_content: str | None,
    mismatch_message: str,
) -> ChatMessage:
    """Verify delete-source continuation identity after the source row is gone.

    Replay success requires the persisted identity snapshot recorded at first
    success; the ``deleted_source_message_id`` marker alone is never sufficient.
    Rows persisted before the snapshot existed fail closed as missing proof.
    ``edited_content`` never creates success on its own: it only constrains the
    expected continuation prefix against the persisted state.
    """
    if not (
        _message_identity_matches(
            existing_message,
            session_id=session_id,
            user_id=user_id,
            message_id=message_id,
        )
        and existing_message.role == MessageRole.ASSISTANT
        and existing_message.continuation_source_message_id is None
        and existing_message.deleted_source_message_id == deleted_source_message_id
        and existing_message.edited_source_message_id is None
    ):
        raise AppException(ValidationErrorCode.FIELD_INVALID, mismatch_message)
    snapshot = existing_message.deleted_source_replay_snapshot
    if snapshot is None:
        raise AppException(
            ChatErrorCode.MESSAGE_NOT_FOUND,
            "Continuation source delete replay proof is not available for this replay.",
        )
    if not _replay_snapshot_matches_existing(
        snapshot,
        existing_message,
        deleted_source_message_id=deleted_source_message_id,
        edited_content=edited_content,
    ):
        raise AppException(ValidationErrorCode.FIELD_INVALID, mismatch_message)
    return existing_message
