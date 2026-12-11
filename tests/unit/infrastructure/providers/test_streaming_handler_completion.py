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


def _model_loading_chunk() -> ChatCompletionChunk:
    return ChatCompletionChunk.model_construct(
        id=None,
        object=None,
        created=0,
        model=None,
        choices=[
            ChunkChoice.model_construct(
                index=0,
                delta=construct_type(value={"reasoning_content": "Queue position: #2"}, type_=ChoiceDelta),
            )
        ],
    )


@pytest.fixture
def sample_request() -> ChatStreamRequest:
    return ChatStreamRequest(
        model="gpt-error",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="test")],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sequence", "expected_count"),
    [([], 0), ([_chunk()], 1), ([_usage_chunk()], 1), ([_model_loading_chunk()], 0)],
    ids=["immediate-eof", "after-content", "usage-without-finish", "model-loading-only"],
)
async def test_eof_without_finish_reason_is_failure(
    streaming_handler: StreamingChatHandler,
    mock_openai_client: MagicMock,
    sample_request: ChatStreamRequest,
    sequence: list[ChatCompletionChunk],
    expected_count: int,
) -> None:
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream(sequence)

    chunks = [
        serialize_chat_stream_event(event)
        async for event in streaming_handler.stream_chat(sample_request, build_api_payload(sample_request))
    ]

    error = next(decode_sse_json(chunk)["error"] for chunk in chunks if '"error_code"' in chunk)
    assert error["error_code"] == ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED.value
    assert error["context"] == {"phase": "provider_eof", "chunk_count": expected_count}
    assert chunks[-1] == "data: [DONE]\n\n"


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
