"""Chat trigger event payload models for the workflow automation contract."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator

from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.generation_record import FinishReason
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    WireModelId,
    WorkflowId,
    WorkflowInteractionId,
)
from filomesa.domain.value_objects.json_types import JsonObject, JsonValue
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.workflow_interaction_models import (
    InteractionComponent,
    InteractionKind,
)


class BeforeStreamStartChatPayload(BaseModel):
    """chat sub-payload for trigger.chat.before_stream_start."""

    model_config = ConfigDict(frozen=True)

    selected_model: WireModelId | None
    conversation_model: WireModelId
    chat_params: JsonObject
    chat_prompt_config: JsonObject | None = None


class BeforeStreamStartEventPayload(BaseModel):
    """Event payload for trigger.chat.before_stream_start."""

    model_config = ConfigDict(frozen=True)

    chat: BeforeStreamStartChatPayload
    request: JsonObject

    @model_validator(mode="after")
    def validate_nullable_selected_model(self) -> BeforeStreamStartEventPayload:
        """Allow a missing model only for automatic conversation title preflight."""
        if self.chat.selected_model is not None:
            return self
        source = self.request.get("source")
        if not isinstance(source, dict):
            raise ValueError("selected_model may be null only for automatic conversation title generation")
        if source.get("kind") != "conversation_title_generate" or source.get("mode") != "auto":
            raise ValueError("selected_model may be null only for automatic conversation title generation")
        return self


class UserMessageSubmittedSourceKind(StrEnum):
    """Source kind vocabulary for trigger.chat.user_message_submitted."""

    CHAT_INPUT = "chat_input"
    MESSAGE_RESEND = "message_resend"
    MESSAGE_EDIT = "message_edit"


class UserMessageSubmittedSourcePayload(BaseModel):
    """source sub-payload for trigger.chat.user_message_submitted."""

    model_config = ConfigDict(frozen=True)

    kind: UserMessageSubmittedSourceKind
    message_id: MessageId | None = None


class UserMessageSubmittedChatPayload(BaseModel):
    """chat sub-payload for trigger.chat.user_message_submitted."""

    model_config = ConfigDict(frozen=True)

    session_id: SessionId | None = None
    is_temp_session: bool
    selected_model: WireModelId
    chat_params: JsonObject
    chat_prompt_config: JsonObject | None = None
    source: UserMessageSubmittedSourcePayload


class UserMessageSubmittedMessagePayload(BaseModel):
    """message sub-payload for trigger.chat.user_message_submitted."""

    model_config = ConfigDict(frozen=True)

    id: MessageId
    role: MessageRole = MessageRole.USER
    # lint: primitive-type-exempt - workflow payload text, not the search-index SearchIndexText value
    text_content: str
    parts: list[ContentPart]
    parent_chat_message_id: MessageId | None = None


class UserMessageSubmittedEventPayload(BaseModel):
    """Event payload for trigger.chat.user_message_submitted."""

    model_config = ConfigDict(frozen=True)

    chat: UserMessageSubmittedChatPayload
    message: UserMessageSubmittedMessagePayload


class SessionOpenedOpenReason(StrEnum):
    """Open reason vocabulary for trigger.chat.session_opened."""

    PAGE_LOAD = "page_load"
    SESSION_SWITCH = "session_switch"
    NEW_TEMP_CHAT = "new_temp_chat"


class StreamFinishedStatus(StrEnum):
    """Stream completion status vocabulary for trigger.chat.stream_finished."""

    FINISHED = "finished"
    ERROR = "error"
    ABORTED = "aborted"


class StreamChatPayload(BaseModel):
    """chat sub-payload shared by trigger.chat.stream_chunk_received / stream_finished."""

    model_config = ConfigDict(frozen=True)

    selected_model: WireModelId
    chat_params: JsonObject
    chat_prompt_config: JsonObject | None = None
    assistant_message_id: MessageId
    regenerating_source_message_id: MessageId | None = None
    continuation_source_message_id: MessageId | None = None


class StreamStructuredOutputStatus(StrEnum):
    """Syntactic state of the cumulative stream content parsed as one JSON document.

    This reports JSON syntax only; it never claims JSON Schema conformance.
    """

    EMPTY = "empty"
    PARTIAL = "partial"
    COMPLETE = "complete"
    INVALID = "invalid"


class StreamStructuredOutputClosedValue(BaseModel):
    """A value whose syntax is final (its closing token has been received)."""

    model_config = ConfigDict(frozen=True)

    path: list[str | int]
    value: JsonValue


class StreamStructuredOutputProjection(BaseModel):
    """Read-only parser view of the cumulative content of a stream_chunk_received payload.

    `snapshot` is a provisional best-effort value and is only set while `status` is partial.
    `value` is the final document and is only meaningful while `status` is complete (it may
    legitimately be JSON null). `closed` lists every syntactically final value so far.
    """

    model_config = ConfigDict(frozen=True)

    status: StreamStructuredOutputStatus
    snapshot: JsonValue | None = None
    value: JsonValue | None = None
    closed: list[StreamStructuredOutputClosedValue]


class StreamChunkReceivedStreamPayload(BaseModel):
    """stream sub-payload for trigger.chat.stream_chunk_received."""

    model_config = ConfigDict(frozen=True)

    sequence: int
    content_delta: str | None = None
    reasoning_delta: str | None = None
    content: str
    reasoning: str
    finish_reason: FinishReason | None = None
    structured_output: StreamStructuredOutputProjection | None = None


class StreamChunkReceivedEventPayload(BaseModel):
    """Event payload for trigger.chat.stream_chunk_received."""

    model_config = ConfigDict(frozen=True)

    chat: StreamChatPayload
    stream: StreamChunkReceivedStreamPayload


class StreamFinishedStreamPayload(BaseModel):
    """stream sub-payload for trigger.chat.stream_finished."""

    model_config = ConfigDict(frozen=True)

    status: StreamFinishedStatus
    content: str
    reasoning: str
    finish_reason: FinishReason | None = None
    error_message: str | None = None


class StreamFinishedEventPayload(BaseModel):
    """Event payload for trigger.chat.stream_finished."""

    model_config = ConfigDict(frozen=True)

    chat: StreamChatPayload
    stream: StreamFinishedStreamPayload
    request: JsonObject
    message: JsonObject | None = None
    telemetry: JsonObject | None = None


class SessionOpenedChatPayload(BaseModel):
    """chat sub-payload for trigger.chat.session_opened."""

    model_config = ConfigDict(frozen=True)

    session_id: SessionId | None = None
    is_temp_session: bool
    open_reason: SessionOpenedOpenReason


class SessionOpenedEventPayload(BaseModel):
    """Event payload for trigger.chat.session_opened."""

    model_config = ConfigDict(frozen=True)

    chat: SessionOpenedChatPayload


class WorkflowUiActionPayload(BaseModel):
    """Structured payload for workflow_ui_action interactions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: str


class WorkflowUiActionEventKind(StrEnum):
    """workflow_ui_action event kind vocabulary for the current interaction model."""

    ACTION_CLICKED = "action_clicked"


class WorkflowUiActionInteractionPayload(BaseModel):
    """interaction sub-payload for trigger.chat.workflow_ui_action."""

    model_config = ConfigDict(frozen=True)

    workflow_id: WorkflowId
    interaction_id: WorkflowInteractionId
    interaction_kind: InteractionKind
    component: InteractionComponent
    event_kind: WorkflowUiActionEventKind
    value: str | None = None
    values: list[JsonValue] | None = None
    payload: WorkflowUiActionPayload | None = None


class WorkflowUiActionChatPayload(BaseModel):
    """chat sub-payload for trigger.chat.workflow_ui_action."""

    model_config = ConfigDict(frozen=True)

    session_id: SessionId | None = None
    message_id: MessageId | None = None
    selected_model: WireModelId | None = None


class WorkflowUiActionRequestPayload(BaseModel):
    """request sub-payload for trigger.chat.workflow_ui_action."""

    model_config = ConfigDict(frozen=True)

    messages: list[JsonObject]


class WorkflowUiActionEventPayload(BaseModel):
    """Event payload for trigger.chat.workflow_ui_action."""

    model_config = ConfigDict(frozen=True)

    interaction: WorkflowUiActionInteractionPayload
    chat: WorkflowUiActionChatPayload
    request: WorkflowUiActionRequestPayload
