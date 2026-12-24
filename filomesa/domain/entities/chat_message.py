"""ChatMessage domain entity."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Self

from pydantic import BaseModel, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DecisionInputPart,
    DecisionOutputPart,
    ReasoningPart,
    TextPart,
)
from filomesa.domain.value_objects.content_part_operations import extract_search_text, semantic_content_parts
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
    PartTelemetry,
    PartTransitionTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, PartId, SearchIndexText, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.source_delete_replay import SourceDeleteContinuationReplaySnapshot


def interrupted_without_output(role: MessageRole, parts: Sequence[object], result: GenerationResult | None) -> bool:
    """Whether a failed or aborted answer holds nothing a provider could read as conversation.

    Reasoning counts as nothing, because it is never replayed to a provider.
    """
    if role != MessageRole.ASSISTANT or result is None:
        return False
    if result.failure is None and result.finish_reason != FinishReason.ABORTED:
        return False
    return all(
        isinstance(part, ReasoningPart) or (isinstance(part, TextPart) and not part.text.strip()) for part in parts
    )


class ChatMessage(BaseModel):
    id: MessageId | None = None
    role: MessageRole
    parts: list[ContentPart]
    text_content: SearchIndexText = ""
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None
    continuation_source_message_id: MessageId | None = None
    deleted_source_message_id: MessageId | None = None
    deleted_source_replay_snapshot: SourceDeleteContinuationReplaySnapshot | None = None
    edited_source_message_id: MessageId | None = None
    session_id: SessionId | None = None
    user_id: UserId | None = None
    parent_chat_message_id: MessageId | None = None
    created_at: datetime | None = None

    @model_validator(mode="after")
    def _derive_text_content(self) -> Self:
        """Derive the search-index text_content. Not for display — see SearchIndexText."""
        if self.role != MessageRole.ASSISTANT and any(isinstance(part, ReasoningPart) for part in self.parts):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Reasoning parts are only allowed in assistant messages",
            )
        if self.role != MessageRole.USER and any(isinstance(part, DecisionInputPart) for part in self.parts):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID, "Decision input parts are only allowed in user messages"
            )
        if self.role != MessageRole.ASSISTANT and any(isinstance(part, DecisionOutputPart) for part in self.parts):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Decision output parts are only allowed in assistant messages",
            )
        self._validate_part_ids()
        self._validate_telemetry_references()
        self._validate_deleted_source_replay_snapshot()
        self.text_content = extract_search_text(self.parts)
        return self

    def _validate_deleted_source_replay_snapshot(self) -> None:
        snapshot = self.deleted_source_replay_snapshot
        if snapshot is None:
            return
        if self.role != MessageRole.ASSISTANT:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Delete-source replay snapshots are only allowed on assistant messages",
            )
        if self.deleted_source_message_id != snapshot.source_message_id:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Delete-source replay snapshot does not match the deleted source marker",
            )
        continuation = snapshot.continuation
        if not (
            continuation.role == self.role
            and continuation.parent_chat_message_id == self.parent_chat_message_id
            and continuation.semantic_parts == semantic_content_parts(self.parts)
            and continuation.generation_request == self.generation_request
            and continuation.generation_result == self.generation_result
            and continuation.generation_telemetry == self.generation_telemetry
            and extract_search_text(self.parts).startswith(snapshot.effective_source.semantic_text(snapshot.source))
        ):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Delete-source replay snapshot does not match the continuation message",
            )

    def _validate_part_ids(self) -> None:
        seen: set[PartId] = set()
        for part in self.parts:
            part_id = part.id
            if part_id in seen:
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    "Duplicate content part id within a message",
                )
            seen.add(part_id)

    def _validate_telemetry_references(self) -> None:
        telemetry = self.generation_telemetry
        if telemetry is None:
            return
        part_ids = {part.id for part in self.parts}
        _validate_part_telemetry_keys(telemetry.part_telemetry, part_ids)
        _validate_transition_references(telemetry.transition_telemetry, part_ids)

    def is_empty(self) -> bool:
        return len(self.parts) == 0 or all(p.is_empty() for p in self.parts)

    def is_interrupted_without_output(self) -> bool:
        return interrupted_without_output(self.role, self.parts, self.generation_result)

    def get_model(self) -> str | None:
        return self.generation_request.model if self.generation_request else None

    def get_tokens_used(self) -> int | None:
        if self.generation_result and self.generation_result.token_usage:
            return self.generation_result.token_usage.total_tokens
        return None

    def is_user_message(self) -> bool:
        return self.role == MessageRole.USER

    def is_assistant_message(self) -> bool:
        return self.role == MessageRole.ASSISTANT

    def is_system_message(self) -> bool:
        return self.role == MessageRole.SYSTEM

    def has_tokens(self) -> bool:
        tokens = self.get_tokens_used()
        return tokens is not None and tokens > 0

    def is_in_session(self, session_id: SessionId) -> bool:
        return self.session_id == session_id

    def belongs_to_user(self, user_id: UserId) -> bool:
        return self.user_id == user_id

    def mark_created(self) -> Self:
        self.created_at = datetime.now(UTC)
        return self


def _validate_part_telemetry_keys(
    part_telemetry: dict[str, PartTelemetry] | None,
    part_ids: set[PartId],
) -> None:
    if not part_telemetry:
        return
    for raw_key in part_telemetry:
        if _coerce_part_id(raw_key) not in part_ids:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "part_telemetry references an unknown part id",
            )


def _validate_transition_references(
    transitions: list[PartTransitionTelemetry] | None,
    part_ids: set[PartId],
) -> None:
    if not transitions:
        return
    for transition in transitions:
        for ref in (transition.from_part_id, transition.to_part_id):
            if ref is not None and ref not in part_ids:
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    "transition_telemetry references an unknown part id",
                )


def _coerce_part_id(value: object) -> PartId | None:
    """Coerce a part_telemetry dict key (JSON string) to a PartId for comparison."""
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError, AttributeError, TypeError:
        return None
