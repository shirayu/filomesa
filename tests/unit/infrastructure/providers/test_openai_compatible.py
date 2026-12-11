"""Tests for OpenAICompatibleProvider behavior."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai.types import Model
from openai.types.chat import ChatCompletion
from openai.types.chat.chat_completion import Choice

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, ProviderChunkEvent, StreamMetadataEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.openai import StubAsyncStream


def _messages() -> list[ProviderMessage]:
    return [ProviderMessage(role=MessageRole.USER, text_content="Hello")]


@pytest.fixture
def openai_client() -> AsyncMock:
    client = AsyncMock()
    client.models = AsyncMock()
    client.chat = MagicMock()
    client.chat.completions = AsyncMock()
    client.with_options = MagicMock(return_value=client)
    return client


@pytest.fixture
def provider(openai_client: AsyncMock) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(openai_client, storage=None)


def test_provider_advertises_request_options_capability(provider: OpenAICompatibleProvider) -> None:
    assert provider.supports_provider_request_options is True


@pytest.mark.asyncio
async def test_get_available_models_returns_data(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    models_payload = MagicMock()
    models_payload.data = [
        Model.model_validate(
            {"id": "model-a", "created": 123, "object": "model", "owned_by": "team-a", "context_length": 4096}
        ),
        Model(id="model-b", created=456, object="model", owned_by="team-b"),
    ]
    openai_client.models.list.return_value = models_payload

    result = await provider.get_available_models()

    assert [model.model_dump() for model in result] == [model.model_dump() for model in models_payload.data]
    assert result[0].model_dump()["context_length"] == 4096
    openai_client.with_options.assert_called_once_with(max_retries=0)
    openai_client.models.list.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_available_models_uses_error_handler(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    openai_client.models.list.side_effect = RuntimeError("boom")
    provider._error_handler = MagicMock()
    provider._error_handler.handle_api_error.side_effect = AppException(
        ServerErrorCode.INTERNAL_ERROR,
        "failed",
    )

    with pytest.raises(AppException):
        await provider.get_available_models()

    provider._error_handler.handle_api_error.assert_called_once()


@pytest.mark.asyncio
async def test_complete_chat_happy_path(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    request = ChatCompletionRequest(messages=_messages(), model="gpt-test", stream=False)
    payload = {"model": "gpt-test", "messages": [{"role": "user", "content": "Hello"}]}
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = payload

    expected = ChatCompletion(
        id="chatcmpl-test",
        object="chat.completion",
        created=0,
        model="gpt-test",
        choices=[],
    )
    openai_client.chat.completions.create.return_value = expected

    result = await provider.complete_chat(request)

    assert result == ChatCompletionResult.model_validate(expected.model_dump())
    assert result.model_dump() == expected.model_dump()
    openai_client.chat.completions.create.assert_awaited_once_with(**payload)


@pytest.mark.asyncio
async def test_complete_chat_removes_content_level_reasoning_from_answer(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    request = ChatCompletionRequest(messages=_messages(), model="reasoning-model", stream=False)
    payload = {"model": "reasoning-model", "messages": [{"role": "user", "content": "Hello"}]}
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = payload

    completion = ChatCompletion(
        id="chatcmpl-reasoning",
        object="chat.completion",
        created=0,
        model="reasoning-model",
        choices=[
            Choice.model_validate(
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": "<think>choose a concise title</think>Conversation title",
                        "reasoning_content": "provider reasoning",
                    },
                }
            )
        ],
    )
    openai_client.chat.completions.create.return_value = completion

    result = await provider.complete_chat(request)

    assert result.choices[0]["message"]["content"] == "Conversation title"
    assert result.choices[0]["message"]["reasoning_content"] == "provider reasoningchoose a concise title"


@pytest.mark.asyncio
async def test_complete_chat_error_path(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    request = ChatCompletionRequest(messages=_messages(), model="gpt-test", stream=False)
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = {"model": "gpt-test"}
    openai_client.chat.completions.create.side_effect = RuntimeError("boom")
    provider._error_handler = MagicMock()
    provider._error_handler.handle_api_error.side_effect = AppException(
        ServerErrorCode.INTERNAL_ERROR,
        "failed",
    )

    with pytest.raises(AppException):
        await provider.complete_chat(request)

    provider._error_handler.handle_api_error.assert_called_once()


@pytest.mark.asyncio
async def test_complete_chat_rejects_stream_response_shape(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    request = ChatCompletionRequest(messages=_messages(), model="gpt-test", stream=False)
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = {"model": "gpt-test"}
    openai_client.chat.completions.create.return_value = StubAsyncStream([])

    with pytest.raises(AppException) as exc_info:
        await provider.complete_chat(request)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    openai_client.chat.completions.create.assert_awaited_once_with(model="gpt-test")


@pytest.mark.asyncio
async def test_stream_chat_delegates_to_streaming_handler(
    provider: OpenAICompatibleProvider,
) -> None:

    from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
    from filomesa.domain.value_objects.message_role import MessageRole

    messages = [
        ProviderMessage(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
        )
    ]
    params = ChatParams(temperature=0.7)

    payload = {"stream": True}
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = payload

    async def _fake_stream(
        stream_request: ChatStreamRequest,
        api_payload: dict[str, object],
    ) -> AsyncGenerator[ChatStreamEvent]:
        assert stream_request.model == "gpt-stream"
        assert api_payload == payload
        yield event_from_sse_fixture("chunk-1")
        yield event_from_sse_fixture("chunk-2")

    provider._streaming_handler = MagicMock()
    provider._streaming_handler.stream_chat = _fake_stream

    chunks: list[ChatStreamEvent] = []
    async for chunk in provider.stream_chat_from_messages(
        messages=messages,
        model="gpt-stream",
        params=params,
    ):
        chunks.append(chunk)

    assert [chunk.choices[0].delta.content for chunk in chunks if isinstance(chunk, ProviderChunkEvent)] == [
        "chunk-1",
        "chunk-2",
    ]


@pytest.mark.asyncio
async def test_stream_chat_from_messages_carries_all_explicit_generation_parameters(
    provider: OpenAICompatibleProvider,
) -> None:
    """Regression: frequency_penalty/presence_penalty/max_completion_tokens must reach the
    ChatStreamRequest built for the production stream path, with max_completion_tokens taking
    priority over max_tokens for the effective provider-bound token limit."""
    from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
    from filomesa.domain.value_objects.message_role import MessageRole

    messages = [
        ProviderMessage(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
        )
    ]
    params = ChatParams(
        temperature=0.5,
        max_tokens=100,
        max_completion_tokens=256,
        top_p=0.9,
        frequency_penalty=0.4,
        presence_penalty=-0.3,
        stop="END",
    )

    captured: dict[str, ChatStreamRequest] = {}
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = {"stream": True}

    async def _fake_stream(
        stream_request: ChatStreamRequest,
        api_payload: dict[str, object],
    ) -> AsyncGenerator[ChatStreamEvent]:
        captured["request"] = stream_request
        yield event_from_sse_fixture("chunk")

    provider._streaming_handler = MagicMock()
    provider._streaming_handler.stream_chat = _fake_stream

    async for _ in provider.stream_chat_from_messages(messages=messages, model="gpt-stream", params=params):
        pass

    stream_request = captured["request"]
    assert stream_request.temperature == 0.5
    assert stream_request.top_p == 0.9
    assert stream_request.frequency_penalty == 0.4
    assert stream_request.presence_penalty == -0.3
    assert stream_request.max_tokens == 256
    assert stream_request.chat_params is params


@pytest.mark.asyncio
async def test_stream_chat_from_messages_falls_back_to_max_tokens_without_max_completion_tokens(
    provider: OpenAICompatibleProvider,
) -> None:
    from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
    from filomesa.domain.value_objects.message_role import MessageRole

    messages = [
        ProviderMessage(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
        )
    ]
    params = ChatParams(max_tokens=128)

    captured: dict[str, ChatStreamRequest] = {}
    provider._request_builder = MagicMock()
    provider._request_builder.build_api_payload.return_value = {"stream": True}

    async def _fake_stream(
        stream_request: ChatStreamRequest,
        api_payload: dict[str, object],
    ) -> AsyncGenerator[ChatStreamEvent]:
        captured["request"] = stream_request
        yield event_from_sse_fixture("chunk")

    provider._streaming_handler = MagicMock()
    provider._streaming_handler.stream_chat = _fake_stream

    async for _ in provider.stream_chat_from_messages(messages=messages, model="gpt-stream", params=params):
        pass

    assert captured["request"].max_tokens == 128


@pytest.mark.asyncio
async def test_stream_chat_from_messages_payload_and_snapshot_agree_on_explicit_values(
    openai_client: AsyncMock,
) -> None:
    """End-to-end regression: the actual provider call payload and the generation-request
    snapshot emitted in stream metadata must reflect the same explicit frequency_penalty,
    presence_penalty, and effective max_tokens values (no divergent computation)."""
    from openai.types.chat import ChatCompletionChunk
    from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
    from openai.types.chat.chat_completion_chunk import ChoiceDelta

    from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
    from filomesa.domain.value_objects.message_role import MessageRole
    from tests.unit.stubs.openai import StubAsyncStream

    real_provider = OpenAICompatibleProvider(openai_client, storage=None)
    messages = [ProviderMessage(role=MessageRole.USER, parts=[TextPart(type=ContentPartType.TEXT, text="Hello")])]
    params = ChatParams(
        temperature=0.5,
        max_tokens=100,
        max_completion_tokens=256,
        frequency_penalty=0.4,
        presence_penalty=-0.3,
        seed=999,
    )
    chunk = ChatCompletionChunk(
        id="chunk-1",
        object="chat.completion.chunk",
        created=0,
        model="gpt-stream",
        choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hi"), finish_reason="stop")],
    )
    openai_client.chat.completions.create.return_value = StubAsyncStream([chunk])

    chunks: list[ChatStreamEvent] = []
    async for c in real_provider.stream_chat_from_messages(messages=messages, model="gpt-stream", params=params):
        chunks.append(c)

    create_kwargs = openai_client.chat.completions.create.await_args.kwargs
    metadata_chunks = [c for c in chunks if isinstance(c, StreamMetadataEvent)]
    assert metadata_chunks[0].generation_request is not None
    snapshot_chat_params = metadata_chunks[0].generation_request.chat_params

    assert create_kwargs["frequency_penalty"] == 0.4
    assert create_kwargs["presence_penalty"] == -0.3
    assert create_kwargs["max_tokens"] == 256
    assert create_kwargs["seed"] == 999
    assert snapshot_chat_params is not None
    assert snapshot_chat_params.frequency_penalty == create_kwargs["frequency_penalty"]
    assert snapshot_chat_params.presence_penalty == create_kwargs["presence_penalty"]
    assert snapshot_chat_params.max_completion_tokens == 256
    assert snapshot_chat_params.seed == create_kwargs["seed"]


@pytest.mark.asyncio
async def test_model_manager_delegation(provider: OpenAICompatibleProvider) -> None:
    async def _fake_stream() -> AsyncGenerator[ModelStatusSnapshot]:
        yield ModelStatusSnapshot(ready_model_ids=["m1"], catalog_refresh_required=True)

    provider._model_manager = MagicMock()
    provider._model_manager.stream_model_status.return_value = _fake_stream()
    provider._model_manager.load_model = AsyncMock()
    provider._model_manager.unload_model = AsyncMock()

    results: list[object] = []
    async for update in provider.stream_model_status():
        results.append(update)

    assert results == [ModelStatusSnapshot(ready_model_ids=["m1"], catalog_refresh_required=True)]
    provider._model_manager.stream_model_status.assert_called_once()

    await provider.load_model("m1")
    provider._model_manager.load_model.assert_awaited_once_with("m1")

    await provider.unload_model("m1")
    provider._model_manager.unload_model.assert_awaited_once_with("m1")

    provider._model_manager.supports_model_management = True
    assert provider.supports_model_management is True

    provider._model_manager.get_performance_stats = AsyncMock(return_value="perf-stats")
    assert await provider.get_performance_stats() == "perf-stats"

    provider._model_manager.supports_llama_swap_config_readback = True
    assert provider.supports_llama_swap_config_readback is True

    provider._model_manager.get_llama_swap_config = AsyncMock(return_value="llama-swap-config")
    assert await provider.get_llama_swap_config() == "llama-swap-config"


def test_supports_litellm_catalog_defaults_to_false(provider: OpenAICompatibleProvider) -> None:
    assert provider.supports_litellm_catalog is False


def test_supports_litellm_catalog_reflects_constructor_flag(openai_client: AsyncMock) -> None:
    provider = OpenAICompatibleProvider(openai_client, storage=None, supports_litellm_catalog=True)
    assert provider.supports_litellm_catalog is True
