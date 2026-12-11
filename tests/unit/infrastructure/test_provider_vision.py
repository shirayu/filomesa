from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, ProviderChunkEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderImagePart, ProviderMessage
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


@pytest.mark.asyncio
async def test_openai_compatible_provider_base64_vision() -> None:
    msg = ProviderMessage(
        role=MessageRole.USER,
        parts=[ProviderImagePart(data=b"small_image_payload", content_type="image/jpeg")],
    )
    storage = AsyncMock(spec=MediaStorageInterface)
    provider = OpenAICompatibleProvider(openai_client=AsyncMock(), storage=storage)
    provider._streaming_handler = MagicMock()

    async def dummy_stream(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        yield event_from_sse_fixture("chunk")

    provider._streaming_handler.stream_chat.side_effect = dummy_stream

    chunks = [chunk async for chunk in provider.stream_chat_from_messages([msg], "gpt-4o", ChatParams(temperature=0.7))]

    assert len(chunks) == 1
    assert isinstance(chunks[0], ProviderChunkEvent)
    assert chunks[0].choices[0].delta.content == "chunk"
    storage.get.assert_not_called()
    api_payload = provider._streaming_handler.stream_chat.call_args[0][1]
    assert api_payload["messages"] == [
        {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,c21hbGxfaW1hZ2VfcGF5bG9hZA=="}}
            ],
        }
    ]
