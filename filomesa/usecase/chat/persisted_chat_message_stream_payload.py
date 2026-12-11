"""Typed wire payload for persisted chat messages emitted by chat streams."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole


class PersistedChatMessageStreamPayload(BaseModel):
    """The persisted assistant message contract carried in a metadata SSE frame."""

    model_config = ConfigDict(extra="forbid")

    id: MessageId
    role: MessageRole
    parts: list[ContentPart]
    session_id: SessionId | None
    user_id: UserId | None
    parent_chat_message_id: MessageId | None
    continuation_source_message_id: MessageId | None = None
    deleted_source_message_id: MessageId | None = None
    edited_source_message_id: MessageId | None = None
    created_at: datetime | None
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None

    @classmethod
    def from_message(cls, message: ChatMessage) -> PersistedChatMessageStreamPayload:
        """Build a stream payload without depending on presentation response mappers."""
        if message.id is None:
            raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Persisted continuation message has no ID")
        return cls(
            id=message.id,
            role=message.role,
            parts=message.parts,
            session_id=message.session_id,
            user_id=message.user_id,
            parent_chat_message_id=message.parent_chat_message_id,
            continuation_source_message_id=message.continuation_source_message_id,
            deleted_source_message_id=message.deleted_source_message_id,
            edited_source_message_id=message.edited_source_message_id,
            created_at=message.created_at,
            generation_request=message.generation_request,
            generation_result=message.generation_result,
            generation_telemetry=message.generation_telemetry,
        )
