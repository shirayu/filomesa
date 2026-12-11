"""Tests for assistant stream persistence state."""

from filomesa.domain.value_objects.chat_stream_event import (
    ProviderChunkEvent,
    StreamChoice,
    StreamDelta,
    StreamMetadataEvent,
)
from filomesa.usecase.chat.stream_persistence import AssistantStreamState


def test_provider_metadata_chunk_is_captured_but_not_yielded_downstream() -> None:
    state = AssistantStreamState()
    chunk = StreamMetadataEvent.model_validate(
        {
            "generation_request": {"model": "e2e/mock"},
            "generation_result": {"finish_reason": "stop", "token_usage": {}},
            "generation_telemetry": {
                "started_at": "2026-07-28T00:00:00Z",
                "completed_at": "2026-07-28T00:00:01Z",
                "time_to_first_token_ms": 1,
            },
        }
    )

    should_yield = state.capture(chunk, None)

    assert should_yield is False
    assert state.metadata.generation_request is not None
    assert state.metadata.generation_request.model == "e2e/mock"
    assert state.metadata.generation_result is not None
    assert state.metadata.generation_result.finish_reason == "stop"


def test_provider_finish_chunk_is_not_yielded_downstream_before_persistence() -> None:
    state = AssistantStreamState()
    chunk = ProviderChunkEvent(
        choices=[StreamChoice(index=0, delta=StreamDelta(), finish_reason="stop")],
        model="mock",
        object="chat.completion.chunk",
    )

    should_yield = state.capture(chunk, None)

    assert should_yield is False
    assert state.content == ""


def test_provider_content_held_for_tag_resolution_is_available_to_partial_persistence() -> None:
    state = AssistantStreamState()
    chunk = ProviderChunkEvent(
        choices=[StreamChoice(index=0, delta=StreamDelta(content=None))],
        pending_content="<think>unfinished",
    )

    assert state.capture(chunk, None) is False
    assert state.content == "<think>unfinished"
    assert state.has_saveable_partial() is True

    state.capture(chunk.model_copy(update={"pending_content": ""}), None)
    assert state.content == ""
