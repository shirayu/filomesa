"""Tests that WHEN_FIELD_SPECS_BY_TRIGGER correctly integrates auto-derived field groups."""

import pytest

from filomesa.domain.value_objects.workflow_chat_event_payloads import StreamFinishedStreamPayload
from filomesa.domain.value_objects.workflow_when_field_derivation import WhenFieldSpecModel
from filomesa.domain.value_objects.workflow_when_fields import (
    BEFORE_STREAM_START_CHAT_FIELD_SPECS,
    STREAM_CHAT_FIELD_SPECS,
    STREAM_CHUNK_FIELD_SPECS,
    STREAM_FINISHED_FIELD_SPECS,
    WHEN_FIELD_SPECS_BY_TRIGGER,
)


@pytest.mark.parametrize(
    ("specs", "expected_paths"),
    [
        (
            BEFORE_STREAM_START_CHAT_FIELD_SPECS,
            (
                "event.chat.selected_model",
                "event.chat.conversation_model",
                "event.chat.chat_params",
                "event.chat.chat_prompt_config",
            ),
        ),
        (
            STREAM_CHAT_FIELD_SPECS,
            (
                "event.chat.selected_model",
                "event.chat.chat_params",
                "event.chat.chat_prompt_config",
                "event.chat.assistant_message_id",
                "event.chat.regenerating_source_message_id",
                "event.chat.continuation_source_message_id",
            ),
        ),
        (
            STREAM_CHUNK_FIELD_SPECS,
            (
                "event.stream.sequence",
                "event.stream.content_delta",
                "event.stream.reasoning_delta",
                "event.stream.content",
                "event.stream.reasoning",
                "event.stream.finish_reason",
                "event.stream.structured_output",
                "event.stream.structured_output.status",
            ),
        ),
    ],
)
def test_auto_derived_spec_groups_cover_expected_paths_in_order(
    specs: tuple[WhenFieldSpecModel, ...], expected_paths: tuple[str, ...]
) -> None:
    assert tuple(spec.path for spec in specs) == expected_paths


def test_stream_finished_field_specs_start_with_auto_derived_stream_fields() -> None:
    auto_derived_paths = tuple(spec.path for spec in STREAM_FINISHED_FIELD_SPECS[:5])
    assert auto_derived_paths == (
        "event.stream.status",
        "event.stream.content",
        "event.stream.reasoning",
        "event.stream.finish_reason",
        "event.stream.error_message",
    )
    assert STREAM_FINISHED_FIELD_SPECS[0].enum_values == ("finished", "error", "aborted")


def test_stream_finished_exposes_no_persisted_failure_diagnosis() -> None:
    """Workflows see an error through ``status`` and ``error_message``; ``GenerationResult.failure`` stays private."""
    assert tuple(spec.path for spec in WHEN_FIELD_SPECS_BY_TRIGGER["trigger.chat.stream_finished"]) == (
        "event.chat.selected_model",
        "event.chat.chat_params",
        "event.chat.chat_prompt_config",
        "event.chat.assistant_message_id",
        "event.chat.regenerating_source_message_id",
        "event.chat.continuation_source_message_id",
        "event.stream.status",
        "event.stream.content",
        "event.stream.reasoning",
        "event.stream.finish_reason",
        "event.stream.error_message",
        "event.message.id",
        "event.message.role",
        "event.message.text_content",
        "event.message.parts",
        "event.request.messages",
        "event.request.messages[n].role",
        "event.request.messages[n].text_content",
        "event.request.messages[n].parts",
        "event.telemetry.generation.time_to_first_token_ms",
        "event.telemetry.generation.generation_duration_ms",
        "event.telemetry.generation.tokens_used",
    )
    assert set(StreamFinishedStreamPayload.model_fields) == {
        "status",
        "content",
        "reasoning",
        "finish_reason",
        "error_message",
    }
