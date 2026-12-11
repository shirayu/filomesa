"""Tests for GetProviderStatusUseCase."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_performance import GpuPerformanceStat, ProviderPerformanceStats
from filomesa.usecase.provider.get_status import (
    GetProviderStatusUseCase,
    GetProviderStatusUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import ProviderStreamingNotImplemented


class _BaseProvider(ProviderStreamingNotImplemented):
    """Implements the required LLMProviderInterface surface as no-ops."""

    async def get_available_models(self) -> list[Model]:
        raise NotImplementedError

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise NotImplementedError

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _noop() -> AsyncGenerator[ModelStatusSnapshot]:
            for ready in ():  # pragma: no cover
                yield ready

        return _noop()

    async def load_model(self, model_id: str) -> None:
        return None

    async def unload_model(self, model_id: str) -> None:
        return None


class _NoCapabilityProvider(_BaseProvider):
    """Provider implementing neither model management nor performance capability."""


class _PerformanceCapableProvider(_BaseProvider):
    def __init__(self, stats: ProviderPerformanceStats | None) -> None:
        self._stats = stats

    @property
    def supports_performance_stats(self) -> bool:
        return True

    async def get_performance_stats(self) -> ProviderPerformanceStats | None:
        return self._stats


class _PerformanceDisabledProvider(_BaseProvider):
    @property
    def supports_performance_stats(self) -> bool:
        return False

    async def get_performance_stats(self) -> ProviderPerformanceStats | None:
        raise AssertionError("should not be called when capability is disabled")


@pytest.mark.asyncio
async def test_get_status_provider_not_found() -> None:
    registry = make_provider_registry()
    usecase = GetProviderStatusUseCase(registry)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(GetProviderStatusUseCaseRequest(provider_id="missing"))

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND


@pytest.mark.asyncio
async def test_get_status_provider_inactive_still_reports_status() -> None:
    """Runtime status is independent of the is_active config flag (see contract docs)."""
    registry = make_provider_registry()
    registry.register("p1", _NoCapabilityProvider(), is_active=False)
    usecase = GetProviderStatusUseCase(registry)

    result = await usecase.execute(GetProviderStatusUseCaseRequest(provider_id="p1"))

    assert result.provider_id == "p1"
    assert result.supported is False
    assert result.performance is None


@pytest.mark.asyncio
async def test_get_status_unsupported_capability() -> None:
    registry = make_provider_registry()
    registry.register("p1", _NoCapabilityProvider())
    usecase = GetProviderStatusUseCase(registry)

    result = await usecase.execute(GetProviderStatusUseCaseRequest(provider_id="p1"))

    assert result.provider_id == "p1"
    assert result.supported is False
    assert result.performance is None


@pytest.mark.asyncio
async def test_get_status_supported_but_capability_disabled() -> None:
    registry = make_provider_registry()
    registry.register("p1", _PerformanceDisabledProvider())
    usecase = GetProviderStatusUseCase(registry)

    result = await usecase.execute(GetProviderStatusUseCaseRequest(provider_id="p1"))

    assert result.supported is False
    assert result.performance is None


@pytest.mark.asyncio
async def test_get_status_supported_but_stats_unavailable() -> None:
    registry = make_provider_registry()
    registry.register("p1", _PerformanceCapableProvider(stats=None))
    usecase = GetProviderStatusUseCase(registry)

    result = await usecase.execute(GetProviderStatusUseCaseRequest(provider_id="p1"))

    assert result.supported is True
    assert result.performance is None


@pytest.mark.asyncio
async def test_get_status_supported_with_stats() -> None:
    stats = ProviderPerformanceStats(
        sampled_at=datetime.now(UTC),
        gpus=[
            GpuPerformanceStat(
                gpu_id="pci:0000:01:00.0",
                name="RTX 4090",
                vram_used_size_bytes=1024,
                vram_total_size_bytes=2048,
            )
        ],
    )
    registry = make_provider_registry()
    registry.register("p1", _PerformanceCapableProvider(stats=stats))
    usecase = GetProviderStatusUseCase(registry)

    result = await usecase.execute(GetProviderStatusUseCaseRequest(provider_id="p1"))

    assert result.supported is True
    assert result.performance is not None
    assert result.performance.gpus[0].name == "RTX 4090"
