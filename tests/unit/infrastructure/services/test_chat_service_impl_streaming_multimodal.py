"""Multimodal streaming tests for ChatServiceImpl."""

from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import DoneEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderImagePart, ProviderMessage
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


@pytest.mark.asyncio
async def test_stream_chat_forwards_resolved_provider_media_unchanged() -> None:
    """Resolved provider media reaches the provider as the same ProviderMessage values."""
    recorded_messages: list[ProviderMessage] | None = None

    async def stream_chat_from_messages(*args: Any, **kwargs: Any):
        nonlocal recorded_messages
        recorded_messages = kwargs["messages"]
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider = MagicMock()
    provider.stream_chat_from_messages.side_effect = stream_chat_from_messages
    chat_service = ChatServiceImpl(provider)
    message = ProviderMessage(
        role=MessageRole.USER,
        parts=[
            TextPart(type=ContentPartType.TEXT, text="Describe this image"),
            ProviderImagePart(data=b"image-bytes", content_type="image/png"),
        ],
    )
    request = ChatStreamRequest(model="gpt-4o", messages=[message])

    chunks = [chunk async for chunk in chat_service.stream_chat(request)]

    assert chunks == [DoneEvent()]
    assert recorded_messages == [message]
