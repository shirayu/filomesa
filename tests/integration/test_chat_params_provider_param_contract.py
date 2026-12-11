"""Literal contract for OpenAI request params accepted or rejected by ChatParams.

Expectations were captured from ``main`` before the SDK-backed types were restored,
so they are independent of the current ``ChatParams`` implementation.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_params import ChatParams

REJECTED_PARAMS: dict[str, dict[str, Any]] = {
    "tool_choice_unknown_string": {"tool_choice": "sometimes"},
    "tool_choice_missing_type": {"tool_choice": {"function": {"name": "x"}}},
    "tools_missing_function": {"tools": [{"type": "function"}]},
    "tools_not_a_list": {"tools": "x"},
    "response_format_unknown_type": {"response_format": {"type": "yaml"}},
    "response_format_json_schema_without_schema": {"response_format": {"type": "json_schema"}},
    "stream_options_non_boolean": {"stream_options": {"include_usage": "maybe"}},
    "audio_unknown_format": {"audio": {"format": "ogg", "voice": "alloy"}},
}

ACCEPTED_PARAMS: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "tool_choice_auto": ({"tool_choice": "auto"}, {"tool_choice": "auto"}),
    "function_tool": (
        {"tools": [{"type": "function", "function": {"name": "f"}}]},
        {"tools": [{"type": "function", "function": {"name": "f"}}]},
    ),
    "json_object_response_format": (
        {"response_format": {"type": "json_object"}},
        {"response_format": {"type": "json_object"}},
    ),
}


@pytest.mark.parametrize("params", REJECTED_PARAMS.values(), ids=REJECTED_PARAMS.keys())
def test_invalid_provider_params_are_rejected(params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ChatParams(**params)


@pytest.mark.parametrize(("params", "expected"), ACCEPTED_PARAMS.values(), ids=ACCEPTED_PARAMS.keys())
def test_valid_provider_params_round_trip(params: dict[str, Any], expected: dict[str, Any]) -> None:
    assert ChatParams(**params).model_dump(exclude_none=True) == expected
