"""Tests for streamed provider refusal normalization."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from openai.types.chat import ChatCompletionChunk

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import (
    build_api_payload,
    decode_sse_json,
)
from tests.unit.stubs.openai import StubAsyncStream


@pytest.mark.asyncio
async def test_stream_refusal_is_emitted_as_content_and_keeps_refusal(mock_openai_client: MagicMock) -> None:
    # Delta shape documented by https://platform.openai.com/docs/api-reference/chat/object
    refusal = "I cannot help with that request."
    chunk = ChatCompletionChunk.model_construct(
        id="c",
        object="chat.completion.chunk",
        created=0,
        model="m",
        choices=[{"index": 0, "delta": {"refusal": refusal}}],
    )
    request = ChatStreamRequest(
        model="m",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
    )
    mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])
    handler = StreamingChatHandler(mock_openai_client)

    events = [frame async for frame in handler.stream_chat(request, build_api_payload(request))]
    delta_event = next(event for event in events if isinstance(event, ProviderChunkEvent))
    delta = delta_event.choices[0].delta
    payload = decode_sse_json(serialize_chat_stream_event(delta_event))

    assert delta.content == refusal
    assert delta.refusal == refusal
    assert payload["choices"][0]["delta"]["content"] == refusal
    assert payload["choices"][0]["delta"]["refusal"] == refusal
