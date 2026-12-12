from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from openai.types.chat import ChatCompletionChunk

from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_loading_stream_event import ModelLoadingStreamEvent
from filomesa.presentation.cli import chat_streaming
from filomesa.presentation.cli.chat_streaming import (
    StreamingErrorData,
    extract_chunk_text,
    parse_stream_event,
    stream_completion,
)
from filomesa.presentation.schemas.responses.streaming import StreamingMetadataResponse


class StubStreamingClient:
    def __init__(self, events: list[str]) -> None:
        self._events = events
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_sse(self, method: str, path: str, **kwargs: object) -> Iterator[str]:
        self.calls.append((method, path, dict(kwargs)))
        return iter(self._events)


def test_stream_completion_returns_empty_output_without_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    """No content chunks should return an empty assistant message."""
    client = StubStreamingClient(
        [
            '{"type":"metadata","generation_request":{"model":"openai/gpt-4.1"},"generation_result":{"token_usage":{"total_tokens":12}},"generation_telemetry":{}}',
            "[DONE]",
        ]
    )
    console = MagicMock()

    monkeypatch.setattr(chat_streaming, "rich_console", console)

    assistant_text, metadata = stream_completion(
        client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}]
    )

    assert assistant_text == ""
    assert metadata is not None
    assert metadata.result is not None
    assert metadata.result.token_usage is not None
    assert metadata.result.token_usage.total_tokens == 12
    console.print_plain.assert_not_called()


def test_stream_completion_returns_empty_output_when_stream_is_immediately_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty stream should return no content and no metadata."""
    client = StubStreamingClient([])
    console = MagicMock()

    monkeypatch.setattr(chat_streaming, "rich_console", console)

    assistant_text, metadata = stream_completion(
        client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}]
    )

    assert assistant_text == ""
    assert metadata is None
    console.print_plain.assert_not_called()


def test_stream_completion_ignores_chunks_without_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chunks with no content should not print output."""
    client = StubStreamingClient(
        [
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{},"finish_reason":null}]}',
            "[DONE]",
        ]
    )
    console = MagicMock()

    monkeypatch.setattr(chat_streaming, "rich_console", console)

    assistant_text, metadata = stream_completion(
        client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}]
    )

    assert assistant_text == ""
    assert metadata is None
    console.print_plain.assert_not_called()


def test_stream_completion_ignores_loading_events_and_returns_only_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubStreamingClient(
        [
            '{"type":"model_loading"}',
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"answer"},"finish_reason":null}]}',
            "[DONE]",
        ]
    )
    console = MagicMock()

    monkeypatch.setattr(chat_streaming, "rich_console", console)

    assistant_text, metadata = stream_completion(
        client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}]
    )

    assert assistant_text == "answer"
    assert metadata is None
    assert console.print_plain.call_args_list == [
        (("answer",), {"style": "white", "end": ""}),
        (("",), {}),
    ]


def test_stream_completion_prints_chunks_without_inserting_newlines(monkeypatch: pytest.MonkeyPatch) -> None:
    """Content chunks should be appended inline until the final newline."""
    client = StubStreamingClient(
        [
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"Help"},"finish_reason":null}]}',
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"er"},"finish_reason":null}]}',
            "[DONE]",
        ]
    )
    console = MagicMock()

    monkeypatch.setattr(chat_streaming, "rich_console", console)

    assistant_text, metadata = stream_completion(
        client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}]
    )

    assert assistant_text == "Helper"
    assert metadata is None
    assert console.print_plain.call_args_list == [
        (("Help",), {"style": "white", "end": ""}),
        (("er",), {"style": "white", "end": ""}),
        (("",), {}),
    ]


def test_stream_completion_raises_for_stream_error_chunk() -> None:
    """Streaming error chunks should be translated to AppException."""
    client = StubStreamingClient(
        [
            '{"error":{"detail":"backend failed","error_id":"11111111-1111-4111-8111-111111111111",'
            '"error_code":"error.chat.contextSizeExceeded",'
            '"category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z",'
            '"type":"context_size_error"}}'
        ]
    )

    with pytest.raises(AppException) as exc_info:
        stream_completion(client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}])

    assert exc_info.value.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert exc_info.value.message == "backend failed"


def test_stream_completion_preserves_null_error_detail() -> None:
    """Streaming error chunks preserve a nullable detail field."""
    client = StubStreamingClient(
        [
            '{"error":{"detail":null,"error_id":"11111111-1111-4111-8111-111111111111",'
            '"error_code":"error.chat.contextSizeExceeded",'
            '"category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z",'
            '"type":"context_size_error"}}'
        ]
    )

    with pytest.raises(AppException) as exc_info:
        stream_completion(client, model="openai/gpt-4.1", messages=[{"role": "user", "content": "hi"}])

    assert exc_info.value.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert exc_info.value.message is None


def test_parse_stream_event_rejects_invalid_json() -> None:
    """Malformed JSON payloads should fail validation."""
    with pytest.raises(AppException) as exc_info:
        parse_stream_event("{broken")

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_parse_stream_event_rejects_non_object_payload() -> None:
    """Streaming payloads must be JSON objects."""
    with pytest.raises(AppException) as exc_info:
        parse_stream_event('["invalid"]')

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_parse_stream_event_returns_metadata_payload() -> None:
    """Metadata payloads should validate to StreamingMetadataResponse."""
    payload = parse_stream_event(
        '{"type":"metadata","generation_request":{"model":"openai/gpt-4.1"},"generation_result":{"token_usage":{"total_tokens":12}},"generation_telemetry":{}}'
    )

    assert isinstance(payload, StreamingMetadataResponse)
    assert payload.generation_request is not None
    assert payload.generation_request.model == "openai/gpt-4.1"
    assert payload.generation_result is not None
    assert payload.generation_result.token_usage is not None
    assert payload.generation_result.token_usage.total_tokens == 12


@pytest.mark.parametrize(
    ("event_json", "queue_position"),
    [
        ('{"type":"model_loading"}', None),
        ('{"type":"model_loading","queue_position":null}', None),
        ('{"type":"model_loading","queue_position":3}', 3),
    ],
)
def test_parse_stream_event_returns_model_loading_payload(event_json: str, queue_position: int | None) -> None:
    payload = parse_stream_event(event_json)

    assert isinstance(payload, ModelLoadingStreamEvent)
    assert payload.queue_position == queue_position


def test_parse_stream_event_returns_error_payload() -> None:
    """Error payloads should validate to the shared streaming error contract."""
    payload = parse_stream_event(
        '{"error":{"detail":"boom","error_id":"11111111-1111-4111-8111-111111111111",'
        '"error_code":"error.chat.contextSizeExceeded",'
        '"category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z",'
        '"type":"context_size_error"}}'
    )

    assert isinstance(payload, StreamingErrorData)
    assert payload.error.detail == "boom"


@pytest.mark.parametrize(
    "type_field",
    ["", '"type":"unknown"'],
)
def test_parse_stream_event_rejects_invalid_streaming_error_type(type_field: str) -> None:
    """SSE error type must be present and belong to the closed vocabulary."""
    payload = (
        '{"error":{"detail":"boom","error_id":"11111111-1111-4111-8111-111111111111",'
        '"error_code":"error.chat.contextSizeExceeded",'
        '"category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z"'
        + (f",{type_field}" if type_field else "")
        + "}}"
    )

    with pytest.raises(AppException) as exc_info:
        parse_stream_event(payload)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_parse_stream_event_falls_back_from_metadata_validation_to_chunk() -> None:
    """Regular completion chunks should bypass metadata validation."""
    payload = parse_stream_event(
        '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":"stop"}]}'
    )

    assert isinstance(payload, ChatCompletionChunk)


def test_parse_stream_event_rejects_unsupported_payload() -> None:
    """Unknown object payloads should fail validation."""
    with pytest.raises(AppException) as exc_info:
        parse_stream_event('{"type":"unknown"}')

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_parse_stream_event_rejects_object_that_fails_metadata_validation() -> None:
    """Invalid metadata-shaped payloads should still be rejected cleanly."""
    with pytest.raises(AppException) as exc_info:
        parse_stream_event('{"model":{"unexpected":"type"}}')

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_parse_stream_event_falls_back_when_metadata_validation_fails() -> None:
    """Payloads where StreamingMetadataResponse validation fails should proceed to next validators."""
    with pytest.raises(AppException) as exc_info:
        parse_stream_event('{"type":"metadata","generation_request":12345}')

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_extract_chunk_text_handles_empty_choices() -> None:
    """Chunks without choices should produce no text."""
    chunk = ChatCompletionChunk.model_validate(
        {"id": "chatcmpl-1", "object": "chat.completion.chunk", "created": 0, "model": "openai/gpt-4.1", "choices": []}
    )

    assert extract_chunk_text(chunk) == ""


def test_extract_chunk_text_handles_none_content() -> None:
    """Chunks with empty deltas should produce no text."""
    chunk = ChatCompletionChunk.model_validate(
        {
            "id": "chatcmpl-1",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "openai/gpt-4.1",
            "choices": [{"index": 0, "delta": {}, "finish_reason": None}],
        }
    )

    assert extract_chunk_text(chunk) == ""
