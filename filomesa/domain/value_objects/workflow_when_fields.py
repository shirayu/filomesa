"""Workflow `when` field metadata shared with generators and editors."""

from __future__ import annotations

from enum import StrEnum

from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.workflow_chat_event_payloads import (
    BeforeStreamStartChatPayload,
    SessionOpenedOpenReason,
    StreamChatPayload,
    StreamChunkReceivedStreamPayload,
    StreamFinishedStatus,
    StreamFinishedStreamPayload,
    StreamStructuredOutputStatus,
    UserMessageSubmittedSourceKind,
    WorkflowUiActionEventKind,
)
from filomesa.domain.value_objects.workflow_interaction_models import (
    InteractionComponent,
    InteractionKind,
)
from filomesa.domain.value_objects.workflow_request_source import (
    BeforeStreamStartRequestSourceKind,
    BeforeStreamStartRequestSourceMode,
)
from filomesa.domain.value_objects.workflow_when_field_derivation import field_specs_from_model
from filomesa.domain.value_objects.workflow_when_field_spec import (
    WhenFieldSpecModel,
    WhenFieldValueType,
)
from filomesa.domain.value_objects.workflow_when_field_spec import field_spec as _field_spec
from filomesa.domain.value_objects.workflow_when_field_spec import field_specs as _field_specs

__all__ = [
    "BEFORE_STREAM_START_CHAT_FIELD_SPECS",
    "STREAM_CHAT_FIELD_SPECS",
    "STREAM_CHUNK_FIELD_SPECS",
    "STREAM_FINISHED_FIELD_SPECS",
    "WHEN_FIELD_PATHS_BY_TRIGGER",
    "WHEN_FIELD_SPECS_BY_TRIGGER",
    "WhenFieldSpecModel",
    "WhenFieldValueType",
]


def _enum_values(enum_cls: type[StrEnum]) -> tuple[str, ...]:
    return tuple(item.value for item in enum_cls)


BEFORE_STREAM_START_REQUEST_SOURCE_KIND_VALUES = _enum_values(BeforeStreamStartRequestSourceKind)
BEFORE_STREAM_START_REQUEST_SOURCE_MODE_VALUES = _enum_values(BeforeStreamStartRequestSourceMode)
STREAM_FINISHED_STATUS_VALUES = _enum_values(StreamFinishedStatus)
SESSION_OPENED_OPEN_REASON_VALUES = _enum_values(SessionOpenedOpenReason)
INTERACTION_KIND_VALUES = _enum_values(InteractionKind)
INTERACTION_COMPONENT_VALUES = _enum_values(InteractionComponent)
WORKFLOW_UI_ACTION_EVENT_KIND_VALUES = _enum_values(WorkflowUiActionEventKind)
USER_MESSAGE_SUBMITTED_SOURCE_KIND_VALUES = _enum_values(UserMessageSubmittedSourceKind)
USER_MESSAGE_ROLE_VALUES = (MessageRole.USER.value,)
STREAM_STRUCTURED_OUTPUT_STATUS_VALUES = _enum_values(StreamStructuredOutputStatus)


# event.chat.* / event.stream.* specs below are auto-derived from the Pydantic chat/stream
# payload models (workflow_chat_event_payloads.py) so the `when` contract cannot drift from
# the models that events.ts actually builds against.
STREAM_CHAT_FIELD_SPECS = field_specs_from_model(
    StreamChatPayload,
    path_prefix="event.chat",
    field_names=(
        "selected_model",
        "chat_params",
        "chat_prompt_config",
        "assistant_message_id",
        "regenerating_source_message_id",
        "continuation_source_message_id",
    ),
)
STREAM_CHUNK_FIELD_SPECS = field_specs_from_model(
    StreamChunkReceivedStreamPayload,
    path_prefix="event.stream",
    field_names=(
        "sequence",
        "content_delta",
        "reasoning_delta",
        "content",
        "reasoning",
        "finish_reason",
    ),
) + (
    _field_spec("event.stream.structured_output", WhenFieldValueType.OBJECT_OR_NULL),
    _field_spec(
        "event.stream.structured_output.status",
        WhenFieldValueType.STRING_OR_NULL,
        enum_values=STREAM_STRUCTURED_OUTPUT_STATUS_VALUES,
    ),
)
STREAM_FINISHED_FIELD_SPECS = field_specs_from_model(
    StreamFinishedStreamPayload,
    path_prefix="event.stream",
    field_names=(
        "status",
        "content",
        "reasoning",
        "finish_reason",
        "error_message",
    ),
) + _field_specs(
    ("event.message.id", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.message.role", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.message.text_content", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.message.parts", WhenFieldValueType.ARRAY_OR_NULL, None),
    ("event.request.messages", WhenFieldValueType.ARRAY, None),
    ("event.request.messages[n].role", WhenFieldValueType.STRING, None),
    ("event.request.messages[n].text_content", WhenFieldValueType.STRING, None),
    ("event.request.messages[n].parts", WhenFieldValueType.ARRAY, None),
    ("event.telemetry.generation.time_to_first_token_ms", WhenFieldValueType.NUMBER_OR_NULL, None),
    ("event.telemetry.generation.generation_duration_ms", WhenFieldValueType.NUMBER_OR_NULL, None),
    ("event.telemetry.generation.tokens_used", WhenFieldValueType.NUMBER_OR_NULL, None),
    # event.telemetry.parts / event.telemetry.transitions use dynamic dict keys and are not supported as when fields
)

SESSION_OPENED_FIELD_SPECS = _field_specs(
    ("event.chat.session_id", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.chat.is_temp_session", WhenFieldValueType.BOOLEAN, None),
    ("event.chat.open_reason", WhenFieldValueType.STRING, SESSION_OPENED_OPEN_REASON_VALUES),
)

WORKFLOW_UI_ACTION_FIELD_SPECS = _field_specs(
    ("event.interaction.workflow_id", WhenFieldValueType.STRING, None),
    ("event.interaction.interaction_id", WhenFieldValueType.STRING, None),
    ("event.interaction.interaction_kind", WhenFieldValueType.STRING, INTERACTION_KIND_VALUES),
    ("event.interaction.component", WhenFieldValueType.STRING, INTERACTION_COMPONENT_VALUES),
    ("event.interaction.event_kind", WhenFieldValueType.STRING, WORKFLOW_UI_ACTION_EVENT_KIND_VALUES),
    ("event.interaction.value", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.interaction.values", WhenFieldValueType.ARRAY_OR_NULL, None),
    ("event.interaction.payload", WhenFieldValueType.OBJECT_OR_NULL, None),
    ("event.interaction.payload.action", WhenFieldValueType.STRING, None),
    ("event.chat.session_id", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.chat.message_id", WhenFieldValueType.STRING_OR_NULL, None),
    ("event.request.messages", WhenFieldValueType.ARRAY, None),
    ("event.request.messages[n].role", WhenFieldValueType.STRING, None),
    ("event.request.messages[n].text_content", WhenFieldValueType.STRING, None),
    ("event.request.messages[n].parts", WhenFieldValueType.ARRAY, None),
)

BEFORE_STREAM_START_CHAT_FIELD_SPECS = field_specs_from_model(
    BeforeStreamStartChatPayload,
    path_prefix="event.chat",
    field_names=("selected_model", "conversation_model", "chat_params", "chat_prompt_config"),
)

WHEN_FIELD_SPECS_BY_TRIGGER: dict[str, tuple[WhenFieldSpecModel, ...]] = {
    "trigger.chat.before_stream_start": (
        *BEFORE_STREAM_START_CHAT_FIELD_SPECS,
        _field_spec("event.request.messages", WhenFieldValueType.ARRAY),
        _field_spec("event.request.messages[n].role", WhenFieldValueType.STRING),
        _field_spec("event.request.messages[n].text_content", WhenFieldValueType.STRING),
        _field_spec("event.request.messages[n].parts", WhenFieldValueType.ARRAY),
        _field_spec("event.request.assistant_message_id", WhenFieldValueType.STRING),
        _field_spec("event.request.regenerating_source_message_id", WhenFieldValueType.STRING_OR_NULL),
        _field_spec("event.request.continuation_source_message_id", WhenFieldValueType.STRING_OR_NULL),
        _field_spec("event.request.has_initial_content", WhenFieldValueType.BOOLEAN),
        _field_spec(
            "event.request.source.kind",
            WhenFieldValueType.STRING,
            enum_values=BEFORE_STREAM_START_REQUEST_SOURCE_KIND_VALUES,
        ),
        _field_spec("event.request.source.message_id", WhenFieldValueType.STRING_OR_NULL),
        _field_spec(
            "event.request.source.mode",
            WhenFieldValueType.STRING_OR_NULL,
            enum_values=BEFORE_STREAM_START_REQUEST_SOURCE_MODE_VALUES,
        ),
    ),
    "trigger.chat.user_message_submitted": (
        _field_spec("event.chat.session_id", WhenFieldValueType.STRING_OR_NULL),
        _field_spec("event.chat.is_temp_session", WhenFieldValueType.BOOLEAN),
        _field_spec("event.chat.selected_model", WhenFieldValueType.STRING),
        _field_spec("event.chat.chat_params", WhenFieldValueType.OBJECT),
        _field_spec("event.chat.chat_prompt_config", WhenFieldValueType.OBJECT_OR_NULL),
        _field_spec(
            "event.chat.source.kind",
            WhenFieldValueType.STRING,
            enum_values=USER_MESSAGE_SUBMITTED_SOURCE_KIND_VALUES,
        ),
        _field_spec("event.chat.source.message_id", WhenFieldValueType.STRING_OR_NULL),
        _field_spec("event.message.id", WhenFieldValueType.STRING),
        _field_spec("event.message.role", WhenFieldValueType.STRING, enum_values=USER_MESSAGE_ROLE_VALUES),
        _field_spec("event.message.text_content", WhenFieldValueType.STRING),
        _field_spec("event.message.parts", WhenFieldValueType.ARRAY),
        _field_spec("event.message.parent_chat_message_id", WhenFieldValueType.STRING_OR_NULL),
    ),
    "trigger.chat.stream_chunk_received": (*STREAM_CHAT_FIELD_SPECS, *STREAM_CHUNK_FIELD_SPECS),
    "trigger.chat.stream_finished": (
        *STREAM_CHAT_FIELD_SPECS,
        *STREAM_FINISHED_FIELD_SPECS,
    ),
    "trigger.chat.session_opened": SESSION_OPENED_FIELD_SPECS,
    "trigger.chat.workflow_ui_action": WORKFLOW_UI_ACTION_FIELD_SPECS,
}

WHEN_FIELD_PATHS_BY_TRIGGER: dict[str, tuple[str, ...]] = {
    trigger: tuple(field.path for field in specs) for trigger, specs in WHEN_FIELD_SPECS_BY_TRIGGER.items()
}
