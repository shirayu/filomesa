"""Lifecycle coverage for providers borrowing the application OpenAI transport."""

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx2
import pytest
from openai.types.chat import ChatCompletionChunk

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.factory import create_llm_provider_from_config
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.usecase.provider.delete import DeleteProviderUseCase, DeleteProviderUseCaseRequest
from filomesa.usecase.provider.update import UpdateProviderUseCase, UpdateProviderUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _BarrierStream(httpx2.AsyncByteStream):
    def __init__(self) -> None:
        self.next_read_started = asyncio.Event()
        self.release = asyncio.Event()
        self.closed = asyncio.Event()

    async def __aiter__(self) -> AsyncGenerator[bytes]:
        yield (
            b'data: {"id":"chatcmpl-test","object":"chat.completion.chunk","created":0,'
            b'"model":"test-model","choices":[{"index":0,"delta":{"content":"first"},'
            b'"finish_reason":null}]}\n\n'
        )
        self.next_read_started.set()
        await self.release.wait()
        yield b"data: [DONE]\n\n"

    async def aclose(self) -> None:
        self.closed.set()


class _TrackedAsyncClient(httpx2.AsyncClient):
    def __init__(self, transport: httpx2.AsyncBaseTransport) -> None:
        super().__init__(transport=transport)
        self.close_calls = 0

    async def aclose(self) -> None:
        self.close_calls += 1
        await super().aclose()


def _config(base_url: str = "https://provider.example/v1") -> ProviderConfig:
    now = datetime.now(UTC)
    return ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url=base_url,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_active_sdk_stream_survives_provider_update_and_delete() -> None:
    response_stream = _BarrierStream()

    async def respond(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=response_stream,
        )

    openai_http_client = _TrackedAsyncClient(transport=httpx2.MockTransport(respond))
    model_management_client = httpx2.AsyncClient()
    config = _config()

    def build_provider(
        provider_config: ProviderConfig,
        api_key: str | None,
        httpx_client: httpx2.AsyncClient,
    ) -> OpenAICompatibleProvider:
        provider = create_llm_provider_from_config(
            provider_config,
            api_key=api_key,
            httpx_client=httpx_client,
            openai_http_client=openai_http_client,
        )
        assert isinstance(provider, OpenAICompatibleProvider)
        return provider

    initial_provider = build_provider(config, "test-key", model_management_client)
    registry = make_provider_registry()
    registry.register(config.id, initial_provider, name=config.name, provider_type=ProviderType.OPENAI_COMPATIBLE)
    uow = StubUnitOfWork()
    await uow.provider_config_command.create(config, "test-key")
    stream = await initial_provider._openai_client.chat.completions.create(
        model="test-model",
        messages=[{"role": "user", "content": "hello"}],
        stream=True,
    )
    iterator = stream.__aiter__()

    try:
        first_chunk = await anext(iterator)
        assert first_chunk.choices[0].delta.content == "first"

        async def read_next_chunk() -> ChatCompletionChunk:
            return await anext(iterator)

        pending_chunk = asyncio.create_task(read_next_chunk())
        await asyncio.wait_for(response_stream.next_read_started.wait(), timeout=1)

        update = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda provider_config, api_key: build_provider(
                provider_config, api_key, model_management_client
            ),
        )
        await update.execute(UpdateProviderUseCaseRequest(provider_id=config.id, base_url="https://updated.example/v1"))
        assert registry.get_any(config.id) is not initial_provider
        assert openai_http_client.close_calls == 0
        assert not openai_http_client.is_closed

        delete = DeleteProviderUseCase(unit_of_work=uow, provider_registry=registry)
        await delete.execute(DeleteProviderUseCaseRequest(provider_id=config.id))
        assert registry.list_provider_ids() == []
        assert openai_http_client.close_calls == 0
        assert not openai_http_client.is_closed

        response_stream.release.set()
        with pytest.raises(StopAsyncIteration):
            await pending_chunk
        assert response_stream.closed.is_set()
        assert openai_http_client.close_calls == 0
        assert not openai_http_client.is_closed
    finally:
        response_stream.release.set()
        await openai_http_client.aclose()
        await model_management_client.aclose()

    assert openai_http_client.close_calls == 1
