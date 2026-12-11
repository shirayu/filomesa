"""Tests for LLMProviderInterface optional capability helpers."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from filomesa.domain.services.llm_provider import (
    LiteLLMCatalogEligibilityCapability,
    ModelManagementCapability,
    ProviderPerformanceCapability,
    supports_litellm_catalog,
    supports_model_management,
    supports_performance_stats,
)
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_performance import ProviderPerformanceStats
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


class _PlainProvider(_BaseProvider):
    """Implements neither optional capability."""


class _CatalogEligibilityProvider(_BaseProvider):
    def __init__(self, *, enabled: bool) -> None:
        self._enabled = enabled

    @property
    def supports_litellm_catalog(self) -> bool:
        return self._enabled


class _ModelManagementOnlyProvider(_BaseProvider):
    def __init__(self, *, enabled: bool) -> None:
        self._enabled = enabled

    @property
    def supports_model_management(self) -> bool:
        return self._enabled


class _PerformanceCapableProvider(_BaseProvider):
    def __init__(self, *, enabled: bool, stats: ProviderPerformanceStats | None = None) -> None:
        self._enabled = enabled
        self._stats = stats

    @property
    def supports_performance_stats(self) -> bool:
        return self._enabled

    async def get_performance_stats(self) -> ProviderPerformanceStats | None:
        return self._stats


def test_supports_model_management_true_for_capable_provider() -> None:
    provider = _ModelManagementOnlyProvider(enabled=True)
    assert isinstance(provider, ModelManagementCapability)
    assert supports_model_management(provider) is True


def test_supports_model_management_false_when_disabled() -> None:
    provider = _ModelManagementOnlyProvider(enabled=False)
    assert supports_model_management(provider) is False


def test_supports_model_management_false_for_provider_without_capability() -> None:
    assert supports_model_management(_PlainProvider()) is False


def test_supports_performance_stats_true_for_capable_provider() -> None:
    provider = _PerformanceCapableProvider(enabled=True)
    assert isinstance(provider, ProviderPerformanceCapability)
    assert supports_performance_stats(provider) is True


def test_supports_performance_stats_false_when_disabled() -> None:
    provider = _PerformanceCapableProvider(enabled=False)
    assert supports_performance_stats(provider) is False


def test_supports_performance_stats_false_for_provider_without_capability() -> None:
    assert supports_performance_stats(_PlainProvider()) is False


def test_model_management_and_performance_capabilities_are_independent() -> None:
    """A provider can implement one capability without the other."""
    provider = _ModelManagementOnlyProvider(enabled=True)
    assert supports_model_management(provider) is True
    assert supports_performance_stats(provider) is False


def test_supports_litellm_catalog_true_for_capable_provider() -> None:
    provider = _CatalogEligibilityProvider(enabled=True)
    assert isinstance(provider, LiteLLMCatalogEligibilityCapability)
    assert supports_litellm_catalog(provider) is True


def test_supports_litellm_catalog_false_when_disabled() -> None:
    provider = _CatalogEligibilityProvider(enabled=False)
    assert supports_litellm_catalog(provider) is False


def test_supports_litellm_catalog_false_for_provider_without_capability() -> None:
    """Fail-closed: a provider that never declares the capability is never eligible."""
    assert supports_litellm_catalog(_PlainProvider()) is False
