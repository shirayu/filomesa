"""ChatParams response_format validation."""

from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot


def test_json_schema_without_schema_is_rejected() -> None:
    with pytest.raises(ValidationError, match="requires a schema"):
        ChatParams.model_validate({"response_format": {"type": "json_schema", "json_schema": {"name": "x"}}})


@pytest.mark.parametrize(
    "response_format",
    [
        {"type": "text"},
        {"type": "json_object"},
        {"type": "json_schema", "json_schema": {"name": "response", "schema": {"type": "object"}}},
    ],
)
def test_valid_response_formats_are_accepted(response_format: dict[str, Any]) -> None:
    params = ChatParams.model_validate({"response_format": response_format})

    assert params.response_format == response_format


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "json_schema"},
        {"type": "nonsense"},
        {"type": "object", "properties": 5},
        {"type": ["object", "bogus"]},
        {"type": "object", "properties": {"nested": {"type": "nonsense"}}},
        {"type": "array", "items": {"type": "bogus"}},
        {"anyOf": [{"type": "bogus"}]},
    ],
)
def test_invalid_schema_shapes_are_rejected(schema: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ChatParams.model_validate(
            {"response_format": {"type": "json_schema", "json_schema": {"name": "response", "schema": schema}}}
        )


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "properties": {"type": {"type": "string"}}},
        {"type": ["object", "null"], "properties": {"value": {"enum": ["bogus"]}}},
        {"type": "array", "items": {"type": "integer"}},
        {"anyOf": [{"type": "string"}, {"type": "null"}]},
        {"type": "object", "properties": {"enabled": True}},
        {"anyOf": [True, {"type": "null"}]},
    ],
)
def test_valid_schema_locations_are_accepted(schema: dict[str, Any]) -> None:
    params = ChatParams.model_validate(
        {"response_format": {"type": "json_schema", "json_schema": {"name": "response", "schema": schema}}}
    )

    assert params.response_format is not None


@pytest.mark.parametrize("response_format", ["json_object", {"type": "xml"}])
def test_type_level_invalid_response_formats_stay_rejected(response_format: object) -> None:
    with pytest.raises(ValidationError):
        ChatParams.model_validate({"response_format": response_format})


def test_generation_snapshot_round_trips_response_format() -> None:
    response_format = {"type": "json_schema", "json_schema": {"name": "response", "schema": {"type": "object"}}}
    snapshot = GenerationRequestSnapshot(chat_params=ChatParams.model_validate({"response_format": response_format}))

    restored = GenerationRequestSnapshot.model_validate_json(snapshot.model_dump_json())

    assert restored.chat_params is not None
    assert restored.chat_params.response_format == response_format
