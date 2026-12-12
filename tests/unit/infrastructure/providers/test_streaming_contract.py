"""Backend streaming provider contract tests."""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import AsyncOpenAI
from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.stubs.openai import StalledAsyncStream


def _decode(chunk: str) -> dict[str, Any]:
    return json.loads(chunk.replace("data: ", "").strip())


def _assert_streaming_error_contract(
    chunks: list[str],
    *,
    expected_error_code: str,
    allow_early_metadata: bool = False,
) -> None:
    """Assert the structured streaming error and terminal event contract."""
    assert chunks[-1] == "data: [DONE]\n\n", f"Last chunk must be [DONE], got: {chunks[-1]!r}"

    error_chunks = [c for c in chunks if '"error"' in c and '"error_code"' in c]
    assert len(error_chunks) == 1, f"Expected exactly one error chunk, got: {error_chunks}"

    error_data = _decode(error_chunks[0])
    error = error_data["error"]
    assert "detail" in error
    assert "type" in error
    assert "error_code" in error
    assert "context" in error
    assert error["error_code"] == expected_error_code

    final_metadata = [c for c in chunks if '"type": "final_metadata"' in c or '"finish_reason": "stop"' in c]
    assert not final_metadata, f"Final metadata must not appear on timeout: {final_metadata}"

    if not allow_early_metadata:
        early_metadata = [c for c in chunks if '"type": "metadata"' in c]
        assert not early_metadata, f"Early metadata must not appear before the first token: {early_metadata}"


def _make_openai_request() -> ChatStreamRequest:
    return ChatStreamRequest(
        model="gpt-4o",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
    )


class TestOpenAICompatibleStalledStreamContract:
    """OpenAI-compatible provider: stalled upstream contract."""

    @pytest.fixture
    def mock_openai_client(self) -> MagicMock:
        client = MagicMock(spec=AsyncOpenAI)
        chat_api = MagicMock()
        completions_api = MagicMock()
        completions_api.create = AsyncMock()
        chat_api.completions = completions_api
        client.chat = chat_api
        return client  # pyright: ignore[reportReturnType]  # MagicMock used as AsyncOpenAI in tests

    @pytest.mark.asyncio
    async def test_stall_before_first_chunk(self, mock_openai_client: MagicMock) -> None:
        handler = StreamingChatHandler(mock_openai_client, first_token_timeout=0.05, inter_chunk_timeout=30.0)
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream()

        chunks = [
            serialize_chat_stream_event(c)
            async for c in handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})
        ]

        _assert_streaming_error_contract(
            chunks,
            expected_error_code="error.externalApi.openaiTimeout",
            allow_early_metadata=False,
        )
        error = _decode([c for c in chunks if '"error_code"' in c][0])["error"]
        assert "first-token" in error["detail"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("model_state", "expected_timeout", "expected_timeout_kind"),
        [
            ("starting", 1.0, "model_load"),
            ("ready", 0.01, "first_token"),
            (None, 0.01, "first_token"),
        ],
    )
    async def test_first_chunk_timeout_uses_model_state_timeout(
        self,
        mock_openai_client: MagicMock,
        model_state: str | None,
        expected_timeout: float,
        expected_timeout_kind: str,
    ) -> None:
        model_state_reader = MagicMock()
        model_state_reader.get_model_state = AsyncMock(return_value=model_state)
        handler = StreamingChatHandler(
            mock_openai_client,
            first_token_timeout=0.01,
            inter_chunk_timeout=30.0,
            stream_model_load_timeout_seconds=1,
            model_state_reader=model_state_reader,
        )
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream()

        chunks = [
            serialize_chat_stream_event(c)
            async for c in handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})
        ]

        error = _decode([c for c in chunks if '"error_code"' in c][0])["error"]
        assert error["context"]["timeout_seconds"] == expected_timeout
        assert error["context"]["timeout_kind"] == expected_timeout_kind
        model_state_reader.get_model_state.assert_awaited_once_with("gpt-4o")

    @pytest.mark.asyncio
    async def test_first_chunk_timeout_falls_back_when_model_state_lookup_fails(
        self, mock_openai_client: MagicMock
    ) -> None:
        model_state_reader = MagicMock()
        model_state_reader.get_model_state = AsyncMock(side_effect=RuntimeError("model manager unavailable"))
        handler = StreamingChatHandler(
            mock_openai_client,
            first_token_timeout=0.01,
            inter_chunk_timeout=30.0,
            model_state_reader=model_state_reader,
        )
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream()

        chunks = [
            serialize_chat_stream_event(c)
            async for c in handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})
        ]

        error = _decode([c for c in chunks if '"error_code"' in c][0])["error"]
        assert error["context"]["timeout_seconds"] == 0.01
        assert error["context"]["timeout_kind"] == "first_token"
        model_state_reader.get_model_state.assert_awaited_once_with("gpt-4o")

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("model_state", "expected_timeout_kind"),
        [("ready", "first_token"), ("starting", "model_load")],
    )
    async def test_loading_only_stream_keeps_first_token_timeout_and_metadata_count(
        self,
        mock_openai_client: MagicMock,
        model_state: str,
        expected_timeout_kind: str,
    ) -> None:
        loading_chunk = construct_type(
            value={"choices": [{"delta": {"reasoning_content": "banner"}}]},
            type_=ChatCompletionChunk,
        )
        assert isinstance(loading_chunk, ChatCompletionChunk)
        model_state_reader = MagicMock()
        model_state_reader.get_model_state = AsyncMock(return_value=model_state)
        handler = StreamingChatHandler(
            mock_openai_client,
            first_token_timeout=0.01,
            inter_chunk_timeout=30.0,
            stream_model_load_timeout_seconds=1,
            model_state_reader=model_state_reader,
            provider_type=ProviderType.LLAMA_SWAP,
        )
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream(prefix=[loading_chunk])

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})
        ]

        error = _decode([chunk for chunk in chunks if '"error_code"' in chunk][0])["error"]
        assert error["context"]["timeout_kind"] == expected_timeout_kind
        assert error["context"]["chunk_count"] == 0
        assert not any('"type": "metadata"' in chunk for chunk in chunks)

    @pytest.mark.asyncio
    async def test_stall_after_one_chunk(self, mock_openai_client: MagicMock) -> None:
        handler = StreamingChatHandler(mock_openai_client, first_token_timeout=60.0, inter_chunk_timeout=0.05)
        first_chunk = ChatCompletionChunk(
            id="c1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model="gpt-4o",
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hi"))],
        )
        mock_openai_client.chat.completions.create.return_value = StalledAsyncStream(prefix=[first_chunk])

        chunks = [
            serialize_chat_stream_event(c)
            async for c in handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})
        ]

        _assert_streaming_error_contract(
            chunks,
            expected_error_code="error.externalApi.openaiTimeout",
            allow_early_metadata=True,
        )
        error = _decode([c for c in chunks if '"error_code"' in c][0])["error"]
        assert "inter-chunk" in error["detail"]

    @pytest.mark.asyncio
    async def test_client_disconnect_closes_provider_stream(self, mock_openai_client: MagicMock) -> None:
        inner_stream = StalledAsyncStream()
        mock_openai_client.chat.completions.create.return_value = inner_stream
        handler = StreamingChatHandler(mock_openai_client)
        generator = handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})

        async def consume() -> None:
            async for _ in generator:
                pass

        consume_task = asyncio.create_task(consume())
        await asyncio.sleep(0)
        consume_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await consume_task

        assert inner_stream.closed

    @pytest.mark.asyncio
    async def test_client_disconnect_waits_for_close_ack_under_recancellation(
        self, mock_openai_client: MagicMock
    ) -> None:
        inner_stream = StalledAsyncStream()
        inner_stream.delay_close = True
        mock_openai_client.chat.completions.create.return_value = inner_stream
        handler = StreamingChatHandler(mock_openai_client)
        generator = handler.stream_chat(_make_openai_request(), {"model": "gpt-4o", "messages": []})

        async def consume() -> None:
            async for _ in generator:
                pass

        consume_task = asyncio.create_task(consume())
        await asyncio.sleep(0)
        consume_task.cancel()
        await asyncio.wait_for(inner_stream.close_started.wait(), timeout=1.0)
        consume_task.cancel()
        await asyncio.sleep(0)
        assert not inner_stream.closed

        inner_stream.close_released.set()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.wait_for(consume_task, timeout=1.0)

        assert inner_stream.closed
