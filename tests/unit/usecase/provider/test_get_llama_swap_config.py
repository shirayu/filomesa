"""Tests for the llama-swap config readback use case."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.provider_config_readback_query import ProviderConfigReadbackQueryRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigReadback,
    LlamaSwapConfigValueState,
    LlamaSwapHealthCheckTimeout,
    LlamaSwapReadbackStatus,
    LlamaSwapReadbackUnavailableReason,
    LlamaSwapSendLoadingState,
)
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.provider.get_llama_swap_config import (
    GetLlamaSwapConfigUseCase,
    GetLlamaSwapConfigUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import ProviderStreamingNotImplemented


class _BaseProvider(ProviderStreamingNotImplemented):
    async def get_available_models(self) -> list[Model]:
        raise NotImplementedError

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise NotImplementedError

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        raise NotImplementedError

    async def load_model(self, model_id: str) -> None:
        raise NotImplementedError

    async def unload_model(self, model_id: str) -> None:
        raise NotImplementedError


class _NoReadbackProvider(_BaseProvider):
    pass


class _DisabledReadbackProvider(_BaseProvider):
    supports_llama_swap_config_readback = False

    async def get_llama_swap_config(self) -> LlamaSwapConfigReadback:
        raise AssertionError("disabled readback capability must not be called")


class _ReadbackProvider(_BaseProvider):
    supports_llama_swap_config_readback = True

    def __init__(self, config: LlamaSwapConfigReadback) -> None:
        self.config = config

    async def get_llama_swap_config(self) -> LlamaSwapConfigReadback:
        return self.config


def _available_config() -> LlamaSwapConfigReadback:
    return LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.AVAILABLE,
        version="v253",
        health_check_timeout=LlamaSwapHealthCheckTimeout(
            state=LlamaSwapConfigValueState.EXPLICIT,
            seconds=500,
        ),
        global_send_loading_state=LlamaSwapSendLoadingState(
            state=LlamaSwapConfigValueState.EXPLICIT,
            value=True,
        ),
        models={},
    )


@pytest.mark.asyncio
async def test_get_config_returns_provider_readback() -> None:
    expected = _available_config()
    registry = make_provider_registry()
    registry.register("llama", _ReadbackProvider(expected), is_active=False)

    result = await GetLlamaSwapConfigUseCase(registry).execute(GetLlamaSwapConfigUseCaseRequest(provider_id="llama"))

    assert result.config == expected


@pytest.mark.asyncio
async def test_get_config_normalizes_missing_capability_to_unavailable() -> None:
    registry = make_provider_registry()
    registry.register("openai", _NoReadbackProvider())

    result = await GetLlamaSwapConfigUseCase(registry).execute(GetLlamaSwapConfigUseCaseRequest(provider_id="openai"))

    assert result.config.status is LlamaSwapReadbackStatus.UNAVAILABLE
    assert result.config.reason is LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION


@pytest.mark.asyncio
async def test_get_config_normalizes_disabled_capability_to_unavailable() -> None:
    registry = make_provider_registry()
    registry.register("llama", _DisabledReadbackProvider())

    result = await GetLlamaSwapConfigUseCase(registry).execute(GetLlamaSwapConfigUseCaseRequest(provider_id="llama"))

    assert result.config.status is LlamaSwapReadbackStatus.UNAVAILABLE
    assert result.config.reason is LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION


@pytest.mark.asyncio
async def test_get_config_uses_saved_stream_timeout_from_unit_of_work() -> None:
    registry = make_provider_registry()
    registry.register("openai", _NoReadbackProvider())

    readback_query = MagicMock(spec=ProviderConfigReadbackQueryRepositoryInterface)
    readback_query.get_by_id = AsyncMock(
        spec=ProviderConfigReadbackQueryRepositoryInterface,
        return_value=ProviderConfig.model_construct(stream_model_load_timeout_seconds=600),
    )
    uow = MagicMock(spec=UnitOfWorkInterface)
    uow.provider_config_readback_query = readback_query
    uow.__aenter__ = AsyncMock(spec=UnitOfWorkInterface.__aenter__, return_value=uow)
    uow.__aexit__ = AsyncMock(spec=UnitOfWorkInterface.__aexit__, return_value=None)

    result = await GetLlamaSwapConfigUseCase(registry, uow).execute(
        GetLlamaSwapConfigUseCaseRequest(provider_id="openai")
    )

    assert result.recommendation.timeout.saved_stream_model_load_timeout_seconds == 600
    assert result.recommendation.timeout.recommended_stream_model_load_timeout_seconds == 120
    assert result.recommendation.loading_state.recommended_global_send_loading_state is True
    readback_query.get_by_id.assert_awaited_once_with("openai")


@pytest.mark.asyncio
async def test_get_config_preserves_provider_not_found_error() -> None:
    registry = make_provider_registry()

    with pytest.raises(AppException) as exc_info:
        await GetLlamaSwapConfigUseCase(registry).execute(GetLlamaSwapConfigUseCaseRequest(provider_id="missing"))

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND
