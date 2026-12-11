"""Closed provider-neutral events carried by internal chat streams."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, TokenCount, UserId
from filomesa.domain.value_objects.json_types import JsonValue
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.streaming_error import StreamingErrorData


class _StreamEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class ChatStreamEventKind(StrEnum):
    PROVIDER_CHUNK = "provider_chunk"
    MODEL_LOADING = "model_loading"
    ERROR = "error"
    DONE = "done"
    CONTROL = "control"
    METADATA = "metadata"


class StreamDelta(_StreamEvent):
    audio: JsonValue | None = None
    content: str | None = None
    function_call: JsonValue | None = None
    refusal: str | None = None
    role: str | None = None
    tool_calls: list[JsonValue] | None = None
    reasoning_content: str | None = None
    reasoning_details: list[JsonValue] | None = None
    reasoning: JsonValue | None = None


class StreamChoice(_StreamEvent):
    index: int = 0
    delta: StreamDelta = Field(default_factory=StreamDelta)
    logprobs: JsonValue | None = None
    finish_reason: str | None = None


class StreamTokenDetails(_StreamEvent):
    accepted_prediction_tokens: int | None = None
    audio_tokens: int | None = None
    reasoning_tokens: int | None = None
    rejected_prediction_tokens: int | None = None
    cached_tokens: int | None = None
    text_tokens: int | None = None


class StreamUsage(_StreamEvent):
    completion_tokens: TokenCount | None = None
    prompt_tokens: TokenCount | None = None
    total_tokens: TokenCount | None = None
    completion_tokens_details: StreamTokenDetails | None = None
    prompt_tokens_details: StreamTokenDetails | None = None


class ProviderChunkEvent(_StreamEvent):
    """An SDK-independent OpenAI-compatible completion chunk."""

    kind: ChatStreamEventKind = ChatStreamEventKind.PROVIDER_CHUNK
    upstream_id: str | None = Field(default=None, alias="id")
    choices: list[StreamChoice] = Field(default_factory=list)  # pyright: ignore[reportUnknownVariableType] - Pydantic binds the annotated field type at model construction
    created: int | None = None
    model: str | None = None
    object: str | None = None
    service_tier: str | None = None
    system_fingerprint: str | None = None
    usage: StreamUsage | None = None
    moderation: JsonValue | None = None
    obfuscation: str | None = None
    # Internal persistence handoff for text held by the provider adapter until a tag closes.
    # Presentation serializes an explicit wire projection and never exposes this field.
    pending_content: str | None = Field(default=None, exclude=True)


class ModelLoadingEvent(_StreamEvent):
    kind: ChatStreamEventKind = ChatStreamEventKind.MODEL_LOADING
    message: str
    queue_position: int | None = None


class StreamErrorEvent(_StreamEvent):
    kind: ChatStreamEventKind = ChatStreamEventKind.ERROR
    data: StreamingErrorData


class DoneEvent(_StreamEvent):
    kind: ChatStreamEventKind = ChatStreamEventKind.DONE


class ControlEvent(_StreamEvent):
    kind: ChatStreamEventKind = ChatStreamEventKind.CONTROL
    data: DurableControlFrame


class PersistedMessageReference(_StreamEvent):
    id: MessageId
    parent_chat_message_id: MessageId | None
    continuation_source_message_id: MessageId | None
    deleted_source_message_id: MessageId | None


class PersistedChatMessageEventPayload(_StreamEvent):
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


class StreamMetadataEvent(_StreamEvent):
    kind: ChatStreamEventKind = ChatStreamEventKind.METADATA
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None
    persisted_chat_message: PersistedChatMessageEventPayload | None = None
    persisted_message: PersistedMessageReference | None = None
    session_revision: SessionRevision | None = None
    persistence_evidence: dict[str, str | int | bool | None] | None = None
    evidence_by_step: dict[str, dict[str, str | int | bool | None]] | None = None


type ChatStreamEvent = Annotated[
    ProviderChunkEvent | ModelLoadingEvent | StreamErrorEvent | DoneEvent | ControlEvent | StreamMetadataEvent,
    Field(),
]

CHAT_STREAM_EVENT_ADAPTER: TypeAdapter[ChatStreamEvent] = TypeAdapter(ChatStreamEvent)
