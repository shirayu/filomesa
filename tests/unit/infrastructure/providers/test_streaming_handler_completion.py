"""Completion-marker contract tests for OpenAI-compatible provider streams."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from openai import APIConnectionError
from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta
from openai.types.completion_usage import CompletionUsage

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import (
    build_api_payload,
    decode_sse_json,
)
from tests.unit.stubs.openai import StubAsyncStream


class SyncCloseFailureStream(StubAsyncStream):
    def close(self) -> None:
        raise RuntimeError("sync close failed")


class AsyncCloseFailureStream(StubAsyncStream):
    async def aclose(self) -> None:
        raise RuntimeError("async close failed")


def _chunk() -> ChatCompletionChunk:
    return ChatCompletionChunk(
        id="chunk-content",
        object="chat.completion.chunk",
        created=0,
        model="gpt-error",
        choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="hello"))],
    )


def _finish_chunk(reason: str = "stop") -> ChatCompletionChunk:
    return ChatCompletionChunk(
        id="chunk-finish",
        object="chat.completion.chunk",
        created=0,
        model="gpt-error",
        choices=[ChunkChoice.model_construct(index=0, delta=ChoiceDelta(), finish_reason=reason)],
    )


def _usage_chunk() -> ChatCompletionChunk:
    return ChatCompletionChunk(
        id="chunk-usage",
        object="chat.completion.chunk",
        created=0,
        model="gpt-error",
        choices=[],
        usage=CompletionUsage(prompt_tokens=2, completion_tokens=1, total_tokens=3),
    )


def _model_loading_chunk(message: str = "\nQueue position: #2 ") -> ChatCompletionChunk:
    return ChatCompletionChunk.model_construct(
        id=None,
        object=None,
        created=0,
        model=None,
        choices=[
            ChunkChoice.model_construct(
                index=0,
                delta=construct_type(value={"reasoning_content": message}, type_=ChoiceDelta),
            )
        ],
    )


def _role_only_chunk() -> ChatCompletionChunk:
    return ChatCompletionChunk(
        id="chunk-role",
        object="chat.completion.chunk",
        created=0,
        model="gpt-error",
        choices=[ChunkChoice(index=0, delta=ChoiceDelta(role="assistant"))],
    )


def _output_chunk(delta: dict[str, object]) -> ChatCompletionChunk:
    chunk = construct_type(
        value={
            "id": "chunk-output",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "gpt-error",
            "choices": [{"index": 0, "delta": delta}],
        },
        type_=ChatCompletionChunk,
    )
    assert isinstance(chunk, ChatCompletionChunk)
    return chunk


@pytest.fixture
def sample_request() -> ChatStreamRequest:
    return ChatStreamRequest(
        model="gpt-error",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="test")],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sequence", "expected_count", "provider_type", "expected_phase"),
    [
        ([], 0, ProviderType.OPENAI_COMPATIBLE, "provider_eof"),
        ([_chunk()], 1, ProviderType.OPENAI_COMPATIBLE, "provider_eof"),
        ([_usage_chunk()], 1, ProviderType.OPENAI_COMPATIBLE, "provider_eof"),
        ([_model_loading_chunk()], 0, ProviderType.LLAMA_SWAP, "provider_load_eof"),
        ([_model_loading_chunk(), _role_only_chunk()], 1, ProviderType.LLAMA_SWAP, "provider_load_eof"),
        ([_model_loading_chunk(), _chunk()], 1, ProviderType.LLAMA_SWAP, "provider_eof"),
        ([_chunk(), _model_loading_chunk()], 1, ProviderType.LLAMA_SWAP, "provider_eof"),
        (
            [_model_loading_chunk(), _output_chunk({"reasoning_content": "thinking"})],
            1,
            ProviderType.LLAMA_SWAP,
            "provider_eof",
        ),
        (
            [
                _model_loading_chunk(),
                _output_chunk(
                    {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call-1",
                                "type": "function",
                                "function": {"name": "lookup", "arguments": "{}"},
                            }
                        ]
                    }
                ),
            ],
            1,
            ProviderType.LLAMA_SWAP,
            "provider_eof",
        ),
    ],
    ids=[
        "immediate-eof",
        "after-content",
        "usage-without-finish",
        "model-loading-only",
        "loading-role-eof",
        "loading-content-eof",
        "content-loading-eof",
        "loading-reasoning-eof",
        "loading-tool-eof",
    ],
)
async def test_eof_without_finish_reason_is_failure(
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
    sequence: list[ChatCompletionChunk],
    expected_count: int,
    provider_type: ProviderType,
    expected_phase: str,
) -> None:
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream(sequence)
    streaming_handler = StreamingChatHandler(mock_openai_client, provider_type=provider_type)

    chunks = [
        serialize_chat_stream_event(event)
        async for event in streaming_handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]

    error = next(decode_sse_json(chunk)["error"] for chunk in chunks if '"error_code"' in chunk)
    assert error["error_code"] == ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED.value
    assert error["context"] == {"phase": expected_phase, "chunk_count": expected_count}
    assert chunks[-1] == "data: [DONE]\n\n"


@pytest.mark.asyncio
async def test_non_llama_swap_preserves_reasoning_with_loading_chunk_shape(
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
) -> None:
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream([_model_loading_chunk(), _finish_chunk()])
    handler = StreamingChatHandler(mock_openai_client)

    chunks = [
        serialize_chat_stream_event(event)
        async for event in handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]
    payloads = [decode_sse_json(chunk) for chunk in chunks if chunk.startswith("data: {")]

    assert not any(payload.get("type") == "model_loading" for payload in payloads)
    assert any(
        payload.get("choices", [{}])[0].get("delta", {}).get("reasoning_content") == "\nQueue position: #2 "
        for payload in payloads
    )


@pytest.mark.asyncio
async def test_llama_swap_loading_events_keep_only_confirmed_queue_position(
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
) -> None:
    fragments = [
        "initial banner\n",
        "Queue",
        " posi",
        "tion:",
        " #2",
        " ",
        "\nremark\n",
        "Queue position: #3 ",
    ]
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream(
        [_model_loading_chunk(fragment) for fragment in fragments] + [_finish_chunk()]
    )
    handler = StreamingChatHandler(mock_openai_client, provider_type=ProviderType.LLAMA_SWAP)

    chunks = [
        serialize_chat_stream_event(event)
        async for event in handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]
    payloads = [decode_sse_json(chunk) for chunk in chunks if chunk.startswith("data: {")]
    loading_events = [payload for payload in payloads if payload.get("type") == "model_loading"]

    assert [payload.get("queue_position") for payload in loading_events] == [
        None,
        None,
        None,
        None,
        None,
        2,
        2,
        3,
    ]
    assert all("message" not in payload for payload in loading_events)
    assert all("Queue" not in chunk and "initial banner" not in chunk and "remark" not in chunk for chunk in chunks)


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["stop", "length", "tool_calls", "vendor_x"])
async def test_finish_reason_allows_normal_eof(
    streaming_handler: StreamingChatHandler,
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
    reason: str,
) -> None:
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream([_finish_chunk(reason)])

    chunks = [
        serialize_chat_stream_event(event)
        async for event in streaming_handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]

    assert not any('"error_code"' in chunk for chunk in chunks)
    assert any('"finish_reason"' in chunk for chunk in chunks)
    assert chunks[-1] == "data: [DONE]\n\n"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "sequence",
    [[_finish_chunk(), _usage_chunk()], [_chunk(), _usage_chunk(), _finish_chunk()]],
    ids=["usage-after-finish", "usage-before-finish"],
)
async def test_usage_chunk_order_does_not_change_completion_evidence(
    streaming_handler: StreamingChatHandler,
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
    sequence: list[ChatCompletionChunk],
) -> None:
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream(sequence)

    chunks = [
        serialize_chat_stream_event(event)
        async for event in streaming_handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]

    assert not any('"error_code"' in chunk for chunk in chunks)
    assert chunks[-1] == "data: [DONE]\n\n"


@pytest.mark.asyncio
@pytest.mark.parametrize("stream_type", [SyncCloseFailureStream, AsyncCloseFailureStream])
async def test_cleanup_failure_does_not_replace_stream_disconnect(
    streaming_handler: StreamingChatHandler,
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
    stream_type: type[StubAsyncStream],
) -> None:
    mock_openai_client.chat.completions.create.return_value = stream_type([APIConnectionError(request=MagicMock())])

    chunks = [
        serialize_chat_stream_event(event)
        async for event in streaming_handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]

    error = next(decode_sse_json(chunk)["error"] for chunk in chunks if '"error_code"' in chunk)
    assert error["error_code"] == ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED.value
    assert error["type"] == "api_error"
    assert chunks[-1] == "data: [DONE]\n\n"


@pytest.mark.asyncio
async def test_unexpected_cleanup_failure_does_not_replace_stream_disconnect(
    streaming_handler: StreamingChatHandler,
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_close(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("unexpected close failure")

    monkeypatch.setattr("filomesa.infrastructure.providers.streaming_handler.close_provider_stream", failing_close)
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream([APIConnectionError(request=MagicMock())])

    chunks = [
        serialize_chat_stream_event(event)
        async for event in streaming_handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]

    error = next(decode_sse_json(chunk)["error"] for chunk in chunks if '"error_code"' in chunk)
    assert error["error_code"] == ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED.value
    assert error["type"] == "api_error"
    assert chunks[-1] == "data: [DONE]\n\n"
