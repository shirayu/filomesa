"""StreamingChatHandler success-path tests."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta
from openai.types.completion_usage import CompletionUsage

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent, StreamMetadataEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.infrastructure.providers.streaming_reasoning_timing import extract_content_and_reasoning_delta
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.stream_chunk_parsing import extract_assistant_deltas_from_stream_chunk
from tests.unit.infrastructure.providers.reasoning_envelope_fixtures import ENVELOPE_CASES, EnvelopeCase
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import (
    build_api_payload,
    decode_sse_json,
)
from tests.unit.stubs.openai import StalledAsyncStream, StubAsyncStream


class DelayedObjectStream:
    """Yield raw upstream-shaped objects after independent per-read delays."""

    def __init__(self, sequence: list[object], delay_seconds: float) -> None:
        self._sequence = sequence
        self._delay_seconds = delay_seconds
        self._index = 0

    async def __anext__(self) -> object:
        if self._index >= len(self._sequence):
            raise StopAsyncIteration
        await asyncio.sleep(self._delay_seconds)
        item = self._sequence[self._index]
        self._index += 1
        return item


class TestStreamingChatHandlerSuccess:
    """Success path tests for StreamingChatHandler."""

    @pytest.mark.asyncio
    async def test_model_loading_chunks_reset_first_token_timeout_and_switch_to_real_chunks(
        self,
        mock_openai_client: MagicMock,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        loading_chunk = construct_type(
            value={"choices": [{"delta": {"reasoning_content": "Queue position: #2 "}}]},
            type_=ChatCompletionChunk,
        )
        assert isinstance(loading_chunk, ChatCompletionChunk)
        real_chunk = ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model="gpt-4o",
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="ready"), finish_reason="stop")],
        )
        mock_openai_client.chat.completions.create.return_value = DelayedObjectStream(
            [loading_chunk, loading_chunk, real_chunk],
            delay_seconds=0.02,
        )
        handler = StreamingChatHandler(
            mock_openai_client,
            first_token_timeout=0.05,
            inter_chunk_timeout=0.05,
            provider_type=ProviderType.LLAMA_SWAP,
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in handler.stream_chat(request, build_api_payload(request))
        ]

        payloads = [decode_sse_json(chunk) for chunk in chunks if chunk.startswith("data: {")]
        loading_events = [payload for payload in payloads if payload.get("type") == "model_loading"]
        assert loading_events == [
            {"type": "model_loading", "queue_position": 2},
            {"type": "model_loading", "queue_position": 2},
        ]
        assert all("reasoning_content" not in chunk for chunk in chunks)
        assert any(payload.get("choices", [{}])[0].get("delta", {}).get("content") == "ready" for payload in payloads)
        assert len([payload for payload in payloads if payload.get("type") == "metadata"]) == 2
        assert chunks[-1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_regular_chunks_do_not_emit_model_loading_events(self, mock_openai_client: MagicMock) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        chunk = ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model="gpt-4o",
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="ready"), finish_reason="stop")],
        )
        reasoning_chunk = construct_type(
            value={"choices": [{"delta": {"reasoning_content": "ordinary reasoning"}}]},
            type_=ChatCompletionChunk,
        )
        assert isinstance(reasoning_chunk, ChatCompletionChunk)
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([reasoning_chunk, chunk])
        handler = StreamingChatHandler(mock_openai_client)

        chunks = [
            serialize_chat_stream_event(chunk_data)
            async for chunk_data in handler.stream_chat(request, build_api_payload(request))
        ]

        payloads = [decode_sse_json(chunk) for chunk in chunks if chunk.startswith("data: {")]
        assert not any(payload.get("type") == "model_loading" for payload in payloads)
        assert any(
            payload.get("choices", [{}])[0].get("delta", {}).get("reasoning_content") == "ordinary reasoning"
            for payload in payloads
        )
        assert any(payload.get("choices", [{}])[0].get("delta", {}).get("content") == "ready" for payload in payloads)

    @pytest.mark.asyncio
    async def test_stream_chat_emits_metadata_with_generated_seed_and_prefix(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[
                ProviderMessage(role=MessageRole.USER, text_content="Hello"),
                ProviderMessage(role=MessageRole.ASSISTANT, text_content="Hi"),
            ],
            chat_params=ChatParams(temperature=0.2),
        )
        api_payload = build_api_payload(request)
        fake_seed = 424242
        randint_stub = MagicMock(return_value=fake_seed)
        monkeypatch.setattr("filomesa.infrastructure.providers.streaming_handler.random.randint", randint_stub)

        chunk_sequence = [
            ChatCompletionChunk(
                id="chunk-1",
                object="chat.completion.chunk",
                created=int(datetime.now(UTC).timestamp()),
                model="gpt-4o",
                choices=[
                    ChunkChoice(index=0, delta=ChoiceDelta(content="Hello")),
                ],
            ),
            ChatCompletionChunk(
                id="chunk-2",
                object="chat.completion.chunk",
                created=int(datetime.now(UTC).timestamp()),
                model="gpt-4o",
                choices=[ChunkChoice(index=0, delta=ChoiceDelta(content=" world"), finish_reason="stop")],
                usage=CompletionUsage(prompt_tokens=5, completion_tokens=7, total_tokens=12),
            ),
        ]
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream(chunk_sequence)

        chunks: list[str] = []
        async for chunk in streaming_handler.stream_chat(request, api_payload):
            chunks.append(serialize_chat_stream_event(chunk))

        assert chunks[-1] == "data: [DONE]\n\n"
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) == 2
        assert metadata_chunks[0] == chunks[0]
        assert metadata_chunks[1] == chunks[-2]

        early_metadata = decode_sse_json(metadata_chunks[0])
        assert early_metadata["generation_request"]["prompt_length"] == len("HelloHi")
        assert early_metadata["generation_request"]["prefix_length"] == len("Hi")
        assert early_metadata["generation_request"]["chat_params"]["seed"] == fake_seed

        final_metadata = decode_sse_json(metadata_chunks[1])
        assert final_metadata["generation_result"]["finish_reason"] == "stop"
        assert final_metadata["generation_result"]["token_usage"]["total_tokens"] == 12
        assert final_metadata["generation_result"]["token_usage"]["prompt_tokens"] == 5
        assert final_metadata["generation_result"]["token_usage"]["completion_tokens"] == 7

        create_kwargs = mock_openai_client.chat.completions.create.await_args.kwargs
        assert create_kwargs["seed"] == fake_seed
        assert create_kwargs["stream"] is True
        assert create_kwargs["stream_options"] == {"include_usage": True}

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("provider_value", "expected"),
        [
            ("length", "length"),
            ("content_filter", "content_filter"),
            ("tool_calls", "tool_calls"),
            ("end_turn", "other"),
        ],
    )
    async def test_stream_chat_final_metadata_normalizes_finish_reason(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        provider_value: str,
        expected: str,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
        )
        chunk = ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model="gpt-4o",
            choices=[
                # model_construct skips the SDK Literal validation so unknown provider values reach the handler
                ChunkChoice.model_construct(index=0, delta=ChoiceDelta(content="Hi"), finish_reason=provider_value),
            ],
        )
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])

        chunks = [c async for c in streaming_handler.stream_chat(request, build_api_payload(request))]

        final_metadata = [c for c in chunks if isinstance(c, StreamMetadataEvent)][-1]
        assert final_metadata.generation_result is not None
        assert final_metadata.generation_result.finish_reason == expected

    @pytest.mark.asyncio
    async def test_stream_chat_close_after_content_does_not_yield_done_during_generator_close(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
        )
        content_chunk = ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model="gpt-4o",
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hello"))],
        )
        upstream = StalledAsyncStream([content_chunk])
        mock_openai_client.chat.completions.create.return_value = upstream
        gen = streaming_handler.stream_chat(request, build_api_payload(request))

        early_metadata = await anext(gen)
        early_metadata = serialize_chat_stream_event(early_metadata)
        assert '"type": "metadata"' in early_metadata
        provider_content = await anext(gen)
        provider_content = serialize_chat_stream_event(provider_content)
        assert '"Hello"' in provider_content

        await gen.aclose()

        assert upstream.closed

    @pytest.mark.asyncio
    async def test_stream_chat_respects_existing_seed_and_custom_stream_options_without_prefix(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o-mini",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Ping?")],
            chat_params=ChatParams(seed=17, temperature=0.1),
        )
        custom_stream_options = {"include_usage": False, "foo": "bar"}
        api_payload = build_api_payload(request, stream_options=custom_stream_options)
        randint_mock = MagicMock()
        monkeypatch.setattr("filomesa.infrastructure.providers.streaming_handler.random.randint", randint_mock)

        chunk = ChatCompletionChunk(
            id="chunk-final",
            object="chat.completion.chunk",
            created=int((datetime.now(UTC) + timedelta(seconds=1)).timestamp()),
            model=request.model,
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Pong!"), finish_reason="stop")],
            usage=CompletionUsage(prompt_tokens=3, completion_tokens=2, total_tokens=5),
        )
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])

        chunks: list[str] = []
        async for chunk_data in streaming_handler.stream_chat(request, api_payload):
            chunks.append(serialize_chat_stream_event(chunk_data))

        assert chunks[-1] == "data: [DONE]\n\n"
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) == 2
        early_metadata = decode_sse_json(metadata_chunks[0])
        assert "prefix_length" not in early_metadata.get("generation_request", {})
        assert early_metadata["generation_request"]["chat_params"]["seed"] == 17

        final_metadata = decode_sse_json(metadata_chunks[1])
        assert final_metadata["generation_result"]["token_usage"]["total_tokens"] == 5
        assert final_metadata["generation_request"]["chat_params"]["seed"] == 17

        create_kwargs = mock_openai_client.chat.completions.create.await_args.kwargs
        assert create_kwargs["stream_options"] is custom_stream_options
        assert create_kwargs["seed"] == 17
        randint_mock.assert_not_called()

    @pytest.mark.asyncio
    async def test_stream_chat_reuses_payload_generated_seed_without_regenerating(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """RequestPayloadBuilder pre-generates a random seed when none is provided;
        StreamingChatHandler must reuse it instead of generating a second, different
        random seed that would silently discard the first one."""
        request = ChatStreamRequest(
            model="gpt-4o-mini",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Ping?")],
            chat_params=ChatParams(temperature=0.1),
        )
        payload_generated_seed = 999111
        api_payload = build_api_payload(request, seed=payload_generated_seed)
        randint_mock = MagicMock(return_value=123456)
        monkeypatch.setattr("filomesa.infrastructure.providers.streaming_handler.random.randint", randint_mock)

        chunk = ChatCompletionChunk(
            id="chunk-final",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model=request.model,
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Pong!"), finish_reason="stop")],
            usage=CompletionUsage(prompt_tokens=3, completion_tokens=2, total_tokens=5),
        )
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])

        chunks: list[str] = []
        async for chunk_data in streaming_handler.stream_chat(request, api_payload):
            chunks.append(serialize_chat_stream_event(chunk_data))

        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        early_metadata = decode_sse_json(metadata_chunks[0])
        assert early_metadata["generation_request"]["chat_params"]["seed"] == payload_generated_seed

        create_kwargs = mock_openai_client.chat.completions.create.await_args.kwargs
        assert create_kwargs["seed"] == payload_generated_seed
        randint_mock.assert_not_called()

    @pytest.mark.asyncio
    async def test_stream_chat_emits_sse_chunks_in_order_without_seed(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o-mini",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Ping")],
        )
        api_payload = build_api_payload(request)
        randint_mock = MagicMock()
        monkeypatch.setattr("filomesa.infrastructure.providers.streaming_handler.random.randint", randint_mock)

        chunk = ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=int(datetime.now(UTC).timestamp()),
            model=request.model,
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Pong"), finish_reason="stop")],
            usage=CompletionUsage(prompt_tokens=2, completion_tokens=2, total_tokens=4),
        )
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])

        chunks = [
            serialize_chat_stream_event(chunk_data)
            async for chunk_data in streaming_handler.stream_chat(request, api_payload)
        ]

        assert len(chunks) == 4
        assert chunks[0].startswith("data: {") and '"type": "metadata"' in chunks[0]
        assert chunks[1] == f"data: {chunk.model_dump_json()}\n\n"
        assert chunks[2].startswith("data: {") and '"type": "metadata"' in chunks[2]
        assert chunks[3] == "data: [DONE]\n\n"

        early_metadata = decode_sse_json(chunks[0])
        assert "chat_params" not in early_metadata.get("generation_request", {})
        final_metadata = decode_sse_json(chunks[2])
        assert final_metadata["generation_result"]["token_usage"]["total_tokens"] == 4

        randint_mock.assert_not_called()
        create_kwargs = mock_openai_client.chat.completions.create.await_args.kwargs
        assert "seed" not in create_kwargs

    @pytest.mark.asyncio
    async def test_stream_chat_empty_stream_without_finish_reason_is_failure(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4o-mini",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Ping")],
        )
        api_payload = build_api_payload(request)
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([])

        chunks = [
            serialize_chat_stream_event(chunk_data)
            async for chunk_data in streaming_handler.stream_chat(request, api_payload)
        ]

        assert len(chunks) == 2
        assert chunks[-1] == "data: [DONE]\n\n"
        error = decode_sse_json(chunks[0])["error"]
        assert error["error_code"] == ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED.value
        assert error["context"] == {"phase": "provider_eof", "chunk_count": 0}


class TestStreamingChatHandlerReasoningEnvelope:
    """The SSE output carries the canonical content/reasoning_content shape."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ENVELOPE_CASES, ids=lambda case: case.name)
    async def test_sse_delta_is_canonical(self, mock_openai_client: MagicMock, case: EnvelopeCase) -> None:
        request = ChatStreamRequest(
            model="m",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        chunk = construct_type(
            value={
                "id": "c",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "m",
                "choices": [{"index": 0, "delta": case.raw_delta}],
            },
            type_=ChatCompletionChunk,
        )
        mock_openai_client.chat.completions.create.return_value = DelayedObjectStream([chunk], delay_seconds=0)
        handler = StreamingChatHandler(mock_openai_client)

        frames = [
            serialize_chat_stream_event(frame)
            async for frame in handler.stream_chat(request, build_api_payload(request))
        ]

        deltas = [
            decode_sse_json(frame)["choices"][0]["delta"]
            for frame in frames
            if frame.startswith("data: {") and '"choices"' in frame
        ]
        assert len(deltas) == 1
        assert deltas[0].get("content") == case.content
        assert deltas[0].get("reasoning_content") == case.reasoning_content
        assert "reasoning" not in deltas[0]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ENVELOPE_CASES, ids=lambda case: case.name)
    async def test_downstream_readers_consume_normalized_sse(
        self, mock_openai_client: MagicMock, case: EnvelopeCase
    ) -> None:
        request = ChatStreamRequest(
            model="m",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="hello")],
        )
        chunk = construct_type(
            value={
                "id": "c",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "m",
                "choices": [{"index": 0, "delta": case.raw_delta}],
            },
            type_=ChatCompletionChunk,
        )
        mock_openai_client.chat.completions.create.return_value = DelayedObjectStream([chunk], delay_seconds=0)
        handler = StreamingChatHandler(mock_openai_client)

        events = [frame async for frame in handler.stream_chat(request, build_api_payload(request))]
        delta_event = next(event for event in events if isinstance(event, ProviderChunkEvent))
        text, reasoning = extract_assistant_deltas_from_stream_chunk(delta_event)
        assert (text, reasoning) == (case.content or "", case.reasoning_content or "")
        serialized = serialize_chat_stream_event(delta_event)
        reparsed = ChatCompletionChunk.model_validate(decode_sse_json(serialized))
        assert extract_content_and_reasoning_delta(reparsed) == (case.content, case.reasoning_content)
