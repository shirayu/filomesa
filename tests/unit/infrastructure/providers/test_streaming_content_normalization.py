"""OpenAI-compatible streaming content normalization contract."""

from collections.abc import Sequence
from unittest.mock import MagicMock

import pytest
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import build_api_payload
from tests.unit.stubs.openai import StubAsyncStream


def _chunk(
    content: str,
    *,
    finish_reason: str | None = None,
) -> ChatCompletionChunk:
    return ChatCompletionChunk(
        id="chunk",
        object="chat.completion.chunk",
        created=0,
        model="m",
        choices=[ChunkChoice.model_construct(index=0, delta=ChoiceDelta(content=content), finish_reason=finish_reason)],
    )


class _ImmediateStream:
    def __init__(self, sequence: Sequence[ChatCompletionChunk]) -> None:
        self._sequence = iter(sequence)

    async def __anext__(self) -> ChatCompletionChunk:
        try:
            return next(self._sequence)
        except StopIteration:
            raise StopAsyncIteration from None


def _request() -> ChatStreamRequest:
    return ChatStreamRequest(
        model="m",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
    )


@pytest.mark.asyncio
async def test_leading_thought_tag_split_across_chunks_becomes_reasoning(mock_openai_client: MagicMock) -> None:
    mock_openai_client.chat.completions.create.return_value = _ImmediateStream(
        [_chunk("<th"), _chunk("ought>plan"), _chunk("ning</thought>Answer")]
    )
    handler = StreamingChatHandler(mock_openai_client)

    events = [event async for event in handler.stream_chat(_request(), build_api_payload(_request()))]
    provider_events = [event for event in events if isinstance(event, ProviderChunkEvent)]

    assert [
        (event.choices[0].delta.content, event.choices[0].delta.reasoning_content) for event in provider_events
    ] == [(None, None), (None, None), ("Answer", "planning")]
    assert all("pending_content" not in serialize_chat_stream_event(event) for event in provider_events)


@pytest.mark.asyncio
async def test_unclosed_think_block_flushes_as_content_on_normal_completion(mock_openai_client: MagicMock) -> None:
    mock_openai_client.chat.completions.create.return_value = _ImmediateStream([_chunk("<think>unfinished")])
    handler = StreamingChatHandler(mock_openai_client)

    events = [event async for event in handler.stream_chat(_request(), build_api_payload(_request()))]
    deltas = [event.choices[0].delta for event in events if isinstance(event, ProviderChunkEvent) and event.choices]

    assert [delta.content for delta in deltas] == [None, "<think>unfinished"]


@pytest.mark.asyncio
async def test_unclosed_thought_block_flushes_before_provider_error(mock_openai_client: MagicMock) -> None:
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream(
        [_chunk("<thought>unfinished"), RuntimeError("failed")]
    )
    handler = StreamingChatHandler(mock_openai_client)

    events = [event async for event in handler.stream_chat(_request(), build_api_payload(_request()))]
    provider_contents = [
        event.choices[0].delta.content for event in events if isinstance(event, ProviderChunkEvent) and event.choices
    ]

    assert provider_contents == [None, "<thought>unfinished"]


@pytest.mark.asyncio
async def test_incomplete_leading_tag_is_flushed_as_content_on_normal_completion(
    mock_openai_client: MagicMock,
) -> None:
    mock_openai_client.chat.completions.create.return_value = _ImmediateStream([_chunk("<th", finish_reason="stop")])
    handler = StreamingChatHandler(mock_openai_client)

    events = [event async for event in handler.stream_chat(_request(), build_api_payload(_request()))]
    provider_contents = [
        event.choices[0].delta.content for event in events if isinstance(event, ProviderChunkEvent) and event.choices
    ]

    assert provider_contents == [None, "<th"]


@pytest.mark.asyncio
async def test_resolved_content_does_not_emit_an_extra_flush_event(mock_openai_client: MagicMock) -> None:
    mock_openai_client.chat.completions.create.return_value = _ImmediateStream([_chunk("answer", finish_reason="stop")])
    handler = StreamingChatHandler(mock_openai_client)

    events = [event async for event in handler.stream_chat(_request(), build_api_payload(_request()))]
    provider_contents = [
        event.choices[0].delta.content for event in events if isinstance(event, ProviderChunkEvent) and event.choices
    ]

    assert provider_contents == ["answer"]
