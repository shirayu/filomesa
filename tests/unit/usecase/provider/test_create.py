"""Tests for CreateProviderUseCase."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import MagicMock

import httpx2
import pytest
from pydantic import SecretStr

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.provider.create import CreateProviderUseCase, CreateProviderUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import UnexpectedProviderStreaming
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class DummyProvider(UnexpectedProviderStreaming):
    """Minimal provider stub for registry registration."""

    async def get_available_models(self) -> list[Model]:
        return []

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise AssertionError("Unexpected complete_chat call")

    def stream_chat(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent]:
        raise AssertionError("Unexpected stream_chat call")

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _noop() -> AsyncGenerator[ModelStatusSnapshot]:
            if _NEVER_YIELDS:
                yield ModelStatusSnapshot()

        return _noop()

    async def load_model(self, model_id: str) -> None:
        return None

    async def unload_model(self, model_id: str) -> None:
        return None


@pytest.mark.asyncio
async def test_create_provider_existing_id_raises() -> None:
    """Creating a provider with existing ID should raise PROVIDER_ALREADY_EXISTS."""
    uow = StubUnitOfWork()
    existing = ProviderConfig(
        id="provider-1",
        name="Existing",
        provider_type="openai_compatible",
        base_url="https://example.com",
    )
    await uow.provider_config_command.create(existing, None)

    registry = make_provider_registry()
    cache = MagicMock(spec=ProviderModelListCacheInterface)
    async with httpx2.AsyncClient():
        usecase = CreateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
            provider_model_list_cache=cache,
        )

        request = CreateProviderUseCaseRequest(
            id="provider-1",
            name="New Provider",
            provider_type="openai_compatible",
            base_url="https://example.com",
            api_key=SecretStr("secret"),
        )

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(request)

        assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_ALREADY_EXISTS
        cache.invalidate.assert_not_called()


@pytest.mark.asyncio
async def test_create_provider_invalidates_reused_id_after_commit() -> None:
    uow = StubUnitOfWork()
    registry = make_provider_registry()
    cache = MagicMock(spec=ProviderModelListCacheInterface)

    def assert_invalidation_after_commit(provider_id: str) -> None:
        assert provider_id == "provider-1"
        uow.assert_committed()

    cache.invalidate.side_effect = assert_invalidation_after_commit

    async with httpx2.AsyncClient():
        usecase = CreateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
            provider_model_list_cache=cache,
        )
        result = await usecase.execute(
            CreateProviderUseCaseRequest(
                id="provider-1",
                name="Provider",
                provider_type="openai_compatible",
                base_url="https://example.com",
            )
        )

    assert result.provider.id == "provider-1"
    assert registry.get("provider-1") is not None
    cache.invalidate.assert_called_once_with("provider-1")


@pytest.mark.asyncio
async def test_create_provider_reserved_id_raises() -> None:
    """Creating a provider with reserved ID should raise RESERVED_PROVIDER_ID."""
    uow = StubUnitOfWork()
    registry = make_provider_registry()

    async with httpx2.AsyncClient():
        usecase = CreateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
        )

        request = CreateProviderUseCaseRequest(
            id="default",
            name="Reserved",
            provider_type="openai_compatible",
            base_url="https://example.com",
        )

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(request)

        assert exc_info.value.error_code == ProviderErrorCode.RESERVED_PROVIDER_ID
        assert exc_info.value.context["validation_errors"] == {
            "": [
                {
                    "type": "value_error",
                    "message": "Value error, Provider ID 'default' is reserved",
                    "location": [],
                }
            ]
        }
