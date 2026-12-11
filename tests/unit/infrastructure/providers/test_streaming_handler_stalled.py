"""StreamingChatHandler stalled-stream (per-read timeout) tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.stubs.openai import StalledAsyncStream


def _build_api_payload(request: ChatStreamRequest, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": request.model,
        "messages": [message.model_dump() for message in request.messages],
    }
    payload.update(overrides)
    return payload


def _decode_sse_json(chunk: str) -> dict[str, Any]:
    return json.loads(chunk.replace("data: ", "").strip())


@pytest.fixture
def mock_openai_client() -> MagicMock:
    client = MagicMock(spec=AsyncOpenAI)
    chat_api = MagicMock()
    completions_api = MagicMock()
    completions_api.create = AsyncMock()
    chat_api.completions = completions_api
    client.chat = chat_api
    return client


class TestStreamingChatHandlerStalledStream:
    """Tests for per-read timeout behaviour when the upstream stream hangs."""

    @pytest.fixture
    def sample_request(self) -> ChatStreamRequest:
        return ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )

    @pytest.fixture
    def sample_payload(self, sample_request: ChatStreamRequest) -> dict[str, Any]:
        return _build_api_payload(sample_request)

    @pytest.mark.asyncio
    async def test_stalled_before_first_chunk_emits_timeout_error_and_done(
        self,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        handler = StreamingChatHandler(mock_openai_client, first_token_timeout=0.05, inter_chunk_timeout=30.0)
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream()

        chunks = [serialize_chat_stream_event(c) async for c in handler.stream_chat(sample_request, sample_payload)]

        assert chunks[-1] == "data: [DONE]\n\n"
        error_data = _decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiTimeout"
        assert error_data["error"]["type"] == "timeout_error"
        assert "first-token" in error_data["error"]["detail"]
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert metadata_chunks == []

    @pytest.mark.asyncio
    async def test_stalled_after_one_chunk_emits_timeout_error_and_done(
        self,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        handler = StreamingChatHandler(mock_openai_client, first_token_timeout=60.0, inter_chunk_timeout=0.05)
        first_chunk = ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model="gpt-4o",
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hi"))],
        )
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream(prefix=[first_chunk])

        chunks = [serialize_chat_stream_event(c) async for c in handler.stream_chat(sample_request, sample_payload)]

        assert chunks[-1] == "data: [DONE]\n\n"
        error_data = _decode_sse_json(chunks[-2])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiTimeout"
        assert error_data["error"]["type"] == "timeout_error"
        assert "inter-chunk" in error_data["error"]["detail"]
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) == 1  # early metadata only; final metadata must not appear
        assert '"time_to_first_token_ms"' in metadata_chunks[0]
