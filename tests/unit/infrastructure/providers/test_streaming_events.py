"""Tests for provider model-loading stream event builders."""

from __future__ import annotations

from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk

from filomesa.infrastructure.providers.streaming_events import (
    build_model_loading_event,
    is_model_loading_chunk,
    model_loading_message,
)


def test_model_loading_message_returns_none_for_regular_chunk() -> None:
    chunk = ChatCompletionChunk(
        id="chunk-1",
        object="chat.completion.chunk",
        created=0,
        model="gpt-4o",
        choices=[],
    )

    assert model_loading_message(chunk) is None


def test_model_loading_message_returns_none_for_empty_loading_chunk() -> None:
    chunk = ChatCompletionChunk.model_construct()

    assert model_loading_message(chunk) is None


def test_build_model_loading_event_returns_null_queue_position_without_prefix() -> None:
    event = build_model_loading_event("Loading model")

    assert event.message == "Loading model"
    assert event.queue_position is None


def test_build_model_loading_event_returns_null_queue_position_for_invalid_value() -> None:
    event = build_model_loading_event("Queue position: #unknown")

    assert event.message == "Queue position: #unknown"
    assert event.queue_position is None


def test_model_loading_message_reads_llama_swap_loading_chunk_with_object() -> None:
    # llama-swap v280+ (#1417) adds object/index/finish_reason to loading chunks but still sends no id/model.
    # v278-v279 sent neither; test_streaming_handler_success covers that older shape.
    chunk = construct_type(
        value={
            "object": "chat.completion.chunk",
            "choices": [{"index": 0, "delta": {"reasoning_content": "Loading"}, "finish_reason": None}],
        },
        type_=ChatCompletionChunk,
    )
    assert isinstance(chunk, ChatCompletionChunk)

    assert is_model_loading_chunk(chunk)
    assert model_loading_message(chunk) == "Loading"


def _chunk_without_id_and_model(choice: dict[str, object]) -> ChatCompletionChunk:
    chunk = construct_type(
        value={"object": "chat.completion.chunk", "choices": [choice]},
        type_=ChatCompletionChunk,
    )
    assert isinstance(chunk, ChatCompletionChunk)
    return chunk


def test_chunk_without_id_and_model_is_not_loading_when_delta_carries_answer_content() -> None:
    chunk = _chunk_without_id_and_model({"index": 0, "delta": {"content": "hello"}, "finish_reason": None})

    assert not is_model_loading_chunk(chunk)
    assert model_loading_message(chunk) is None


def test_chunk_without_id_and_model_is_not_loading_when_delta_carries_reasoning_and_content() -> None:
    chunk = _chunk_without_id_and_model(
        {"index": 0, "delta": {"reasoning_content": "think", "content": "hello"}, "finish_reason": None}
    )

    assert not is_model_loading_chunk(chunk)


def test_chunk_without_id_and_model_is_not_loading_when_delta_carries_tool_calls() -> None:
    chunk = _chunk_without_id_and_model(
        {
            "index": 0,
            "delta": {"tool_calls": [{"index": 0, "function": {"name": "f", "arguments": "{}"}}]},
            "finish_reason": None,
        }
    )

    assert not is_model_loading_chunk(chunk)


def test_chunk_without_id_and_model_is_not_loading_when_it_finishes() -> None:
    chunk = _chunk_without_id_and_model({"index": 0, "delta": {"reasoning_content": "x"}, "finish_reason": "stop"})

    assert not is_model_loading_chunk(chunk)


def test_chunk_without_id_and_model_is_not_loading_when_choices_are_empty() -> None:
    chunk = construct_type(
        value={"object": "chat.completion.chunk", "choices": []},
        type_=ChatCompletionChunk,
    )
    assert isinstance(chunk, ChatCompletionChunk)

    assert not is_model_loading_chunk(chunk)


def test_chunk_without_id_and_model_is_not_loading_without_reasoning_content() -> None:
    choices: list[dict[str, object]] = [{"index": 0}, {"index": 0, "delta": {}}]
    for choice in choices:
        assert not is_model_loading_chunk(_chunk_without_id_and_model(choice))


def test_chunk_with_id_is_not_loading_even_when_delta_has_only_reasoning() -> None:
    chunk = construct_type(
        value={
            "id": "chunk-1",
            "object": "chat.completion.chunk",
            "model": "m",
            "choices": [{"index": 0, "delta": {"reasoning_content": "think"}, "finish_reason": None}],
        },
        type_=ChatCompletionChunk,
    )
    assert isinstance(chunk, ChatCompletionChunk)

    assert not is_model_loading_chunk(chunk)
