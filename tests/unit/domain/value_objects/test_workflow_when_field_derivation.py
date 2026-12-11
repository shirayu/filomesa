"""Tests for auto-deriving WhenFieldSpec entries from Pydantic model annotations."""

import pytest
from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.workflow_chat_event_payloads import (
    BeforeStreamStartChatPayload,
    StreamChatPayload,
    StreamChunkReceivedStreamPayload,
    StreamFinishedStreamPayload,
)
from filomesa.domain.value_objects.workflow_when_field_derivation import field_spec_from_model
from filomesa.domain.value_objects.workflow_when_field_spec import WhenFieldValueType


def test_derives_nullable_string_for_wire_model_id_in_auto_title_preflight() -> None:
    spec = field_spec_from_model(BeforeStreamStartChatPayload, "selected_model", path="event.chat.selected_model")
    assert spec.value_type == WhenFieldValueType.STRING_OR_NULL
    assert spec.enum_values is None


def test_derives_required_string_for_conversation_model() -> None:
    spec = field_spec_from_model(
        BeforeStreamStartChatPayload, "conversation_model", path="event.chat.conversation_model"
    )
    assert spec.value_type == WhenFieldValueType.STRING
    assert spec.enum_values is None


def test_derives_object_for_json_object() -> None:
    spec = field_spec_from_model(BeforeStreamStartChatPayload, "chat_params", path="event.chat.chat_params")
    assert spec.value_type == WhenFieldValueType.OBJECT


def test_derives_object_or_null_for_optional_json_object() -> None:
    spec = field_spec_from_model(
        BeforeStreamStartChatPayload, "chat_prompt_config", path="event.chat.chat_prompt_config"
    )
    assert spec.value_type == WhenFieldValueType.OBJECT_OR_NULL


def test_derives_string_or_null_for_optional_uuid() -> None:
    spec = field_spec_from_model(
        StreamChatPayload, "regenerating_source_message_id", path="event.chat.regenerating_source_message_id"
    )
    assert spec.value_type == WhenFieldValueType.STRING_OR_NULL


def test_derives_number_for_int() -> None:
    spec = field_spec_from_model(StreamChunkReceivedStreamPayload, "sequence", path="event.stream.sequence")
    assert spec.value_type == WhenFieldValueType.NUMBER


def test_derives_string_with_enum_values_for_strenum() -> None:
    spec = field_spec_from_model(StreamFinishedStreamPayload, "status", path="event.stream.status")
    assert spec.value_type == WhenFieldValueType.STRING
    assert spec.enum_values == ("finished", "error", "aborted")


class _ArrayFieldModel(BaseModel):
    """Local fixture model exercising list-annotated fields for derivation."""

    model_config = ConfigDict(frozen=True)

    tags: list[str]
    coordinates: tuple[float, ...] | None = None


class _UnsupportedUnionModel(BaseModel):
    """Local fixture model exercising an unsupported multi-type union."""

    model_config = ConfigDict(frozen=True)

    value: str | int


class _UnsupportedScalarModel(BaseModel):
    """Local fixture model exercising a scalar type with no derivation mapping."""

    model_config = ConfigDict(frozen=True)

    payload: bytes


def test_derives_array_for_list_annotation() -> None:
    spec = field_spec_from_model(_ArrayFieldModel, "tags", path="event.fixture.tags")
    assert spec.value_type == WhenFieldValueType.ARRAY


def test_derives_array_or_null_for_optional_tuple_annotation() -> None:
    spec = field_spec_from_model(_ArrayFieldModel, "coordinates", path="event.fixture.coordinates")
    assert spec.value_type == WhenFieldValueType.ARRAY_OR_NULL


def test_raises_for_unsupported_multi_type_union() -> None:
    with pytest.raises(TypeError, match="unsupported union shape"):
        field_spec_from_model(_UnsupportedUnionModel, "value", path="event.fixture.value")


def test_raises_for_unsupported_scalar_type() -> None:
    with pytest.raises(TypeError, match="unsupported annotation"):
        field_spec_from_model(_UnsupportedScalarModel, "payload", path="event.fixture.payload")
