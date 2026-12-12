"""Tests for provider model-loading stream event builders."""

from __future__ import annotations

from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk

from filomesa.infrastructure.providers.streaming_events import (
    LlamaSwapLoadingParser,
    build_model_loading_event,
    is_model_loading_chunk,
)


def test_loading_parser_returns_confirmed_fragmented_queue_position_only() -> None:
    parser = LlamaSwapLoadingParser()
    assert [parser.consume(part) for part in ("Queue", " posi", "tion:", " #123", "4", " ")] == [
        None,
        None,
        None,
        None,
        None,
        1234,
    ]


def test_loading_parser_holds_last_position_and_rejects_incomplete_or_oversized_candidates() -> None:
    parser = LlamaSwapLoadingParser()
    parser.consume("Queue position: #12 ")
    assert parser.consume("\nremark") == 12
    assert parser.consume("\nQueue position: #8") == 12
    assert parser.consume("\nQueue position: #3 ") == 3
    assert LlamaSwapLoadingParser().consume("Queue position: #1234") is None
    assert LlamaSwapLoadingParser().consume("Queue position: #" + "9" * 70 + " ") is None


def test_model_loading_event_contains_only_structured_position() -> None:
    parser = LlamaSwapLoadingParser()
    assert build_model_loading_event("initial banner\n", parser).queue_position is None
    assert build_model_loading_event("Queue position: #2 ", parser).queue_position == 2


def test_is_model_loading_chunk_rejects_regular_chunk() -> None:
    chunk = ChatCompletionChunk(
        id="chunk-1",
        object="chat.completion.chunk",
        created=0,
        model="gpt-4o",
        choices=[],
    )

    assert not is_model_loading_chunk(chunk)


def test_is_model_loading_chunk_returns_false_for_empty_chunk() -> None:
    chunk = ChatCompletionChunk.model_construct()

    assert not is_model_loading_chunk(chunk)


def test_is_model_loading_chunk_reads_llama_swap_loading_chunk_with_object() -> None:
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
