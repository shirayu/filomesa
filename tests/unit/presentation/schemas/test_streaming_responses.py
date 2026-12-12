"""Tests for streaming response schema helpers."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.model_loading_stream_event import ModelLoadingStreamEvent
from filomesa.presentation.app_factory import create_schema_app
from filomesa.presentation.schemas.responses import streaming as streaming_schema
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationStepKind
from tests.factories import validate_json_array, validate_json_object


def test_streaming_metadata_response_schema_inlines_persisted_message_contract() -> None:
    schema = streaming_schema.streaming_metadata_response_schema()

    properties = validate_json_object(schema["properties"])
    persisted_message = validate_json_object(properties["persisted_message"])
    persisted_any_of = validate_json_array(persisted_message["anyOf"])
    message_schema = validate_json_object(persisted_any_of[0])
    message_properties = validate_json_object(message_schema["properties"])

    assert persisted_any_of[1] == {"type": "null"}
    assert message_schema["additionalProperties"] is False
    assert message_schema["required"] == ["id"]
    assert message_properties["id"] == {"type": "string", "format": "uuid"}
    assert "deleted_source_message_id" in message_properties


def test_streaming_metadata_response_schema_preserves_default_alongside_inlined_ref() -> None:
    schema = streaming_schema.streaming_metadata_response_schema()

    properties = validate_json_object(schema["properties"])
    persisted_chat_message = validate_json_object(properties["persisted_chat_message"])
    payload_schema = validate_json_object(validate_json_array(persisted_chat_message["anyOf"])[0])
    parts_schema = validate_json_object(payload_schema["properties"])["parts"]
    items_schema = validate_json_object(validate_json_object(parts_schema)["items"])
    part_variants = validate_json_array(items_schema["oneOf"])
    text_attachment_variants = [
        validate_json_object(variant)
        for variant in part_variants
        if validate_json_object(variant).get("title") == "TextAttachmentPart"
    ]
    assert len(text_attachment_variants) == 1
    kind_schema = validate_json_object(text_attachment_variants[0]["properties"])["kind"]

    assert validate_json_object(kind_schema)["default"] == "user_attachment"


def test_streaming_metadata_response_schema_has_no_unresolved_refs() -> None:
    schema = streaming_schema.streaming_metadata_response_schema()

    rendered = str(schema)
    assert "$defs" not in schema
    assert "$ref" not in rendered


def test_resolve_schema_reference_returns_empty_for_unknown_definition() -> None:
    """Unknown inline schema references fail closed instead of leaking an unresolved ref."""
    assert (
        streaming_schema._resolve_schema_value(  # pyright: ignore[reportPrivateUsage]  # helper contract branch
            {"$ref": "#/$defs/Unknown"}, {}, resolving=set()
        )
        == {}
    )


def test_streaming_metadata_response_schema_inlines_step_keyed_evidence_contract() -> None:
    schema = streaming_schema.streaming_metadata_response_schema()

    properties = validate_json_object(schema["properties"])
    evidence_by_step = validate_json_object(properties["evidence_by_step"])
    evidence_by_step_schema = validate_json_object(validate_json_array(evidence_by_step["anyOf"])[0])
    evidence_schema = validate_json_object(evidence_by_step_schema["additionalProperties"])
    evidence_properties = validate_json_object(evidence_schema["properties"])

    assert evidence_by_step_schema["propertyNames"] == {"enum": [item.value for item in PersistedMutationStepKind]}
    assert evidence_properties["session_id"] == {"type": "string", "format": "uuid"}
    assert evidence_properties["session_revision"] == {"type": "integer", "minimum": 1}
    assert "deleted_source_message_id" in evidence_properties


def test_streaming_error_response_schema_extends_shared_error_response() -> None:
    schema = streaming_schema.streaming_error_response_schema()

    error_schema = validate_json_object(validate_json_object(schema["properties"])["error"])
    all_of = validate_json_array(error_schema["allOf"])
    assert all_of[0] == {"$ref": "#/components/schemas/ErrorResponse"}
    extension = validate_json_object(all_of[1])
    assert extension["required"] == ["type"]
    assert validate_json_object(extension["properties"])["type"] == {
        "$ref": "#/components/schemas/StreamingErrorType",
    }


def test_model_loading_stream_event_schema_is_closed() -> None:
    schema = streaming_schema.model_loading_stream_event_schema()

    assert schema["required"] == ["type"]
    assert schema["properties"]["type"] == {
        "$ref": "#/$defs/ModelLoadingStreamEventType",
    }
    assert schema["$defs"]["ModelLoadingStreamEventType"]["enum"] == ["model_loading"]
    assert schema["properties"]["queue_position"]["anyOf"] == [
        {"minimum": 0, "type": "integer"},
        {"type": "null"},
    ]
    with pytest.raises(ValidationError):
        ModelLoadingStreamEvent.model_validate({})


def test_streaming_response_schema_is_registered_for_all_chat_sse_endpoints() -> None:
    expected_paths = {
        "/api/chat/completions",
        "/api/sessions/{session_id}/messages",
        "/api/sessions/{session_id}/messages/{message_id}/continue",
    }
    openapi = create_schema_app().openapi()
    paths = openapi["paths"]
    components = validate_json_object(openapi["components"])
    schemas = validate_json_object(components["schemas"])
    assert schemas["StreamingErrorType"] == {
        "description": "Closed vocabulary for the kind of error emitted in an SSE stream.",
        "enum": [
            "streaming_error",
            "validation_error",
            "rate_limit_error",
            "timeout_error",
            "api_error",
            "model_error",
            "context_size_error",
        ],
        "title": "StreamingErrorType",
        "type": "string",
    }

    registered_paths = {
        path for path in expected_paths if "text/event-stream" in paths[path]["post"]["responses"]["200"]["content"]
    }
    assert registered_paths == expected_paths

    for path in expected_paths:
        stream_schema = paths[path]["post"]["responses"]["200"]["content"]["text/event-stream"]["schema"]
        error_branch = stream_schema["oneOf"][2]
        assert error_branch["properties"]["error"]["allOf"][0] == {"$ref": "#/components/schemas/ErrorResponse"}
