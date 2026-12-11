"""LLM Provider domain service interface."""

from collections.abc import AsyncGenerator, Callable
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import ProviderModelId, WireModelId
from filomesa.domain.value_objects.llama_swap_config import LlamaSwapConfigReadback
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapCompatibility
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_draft_model_test import ProviderDraftModelTestResult
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_performance import ProviderPerformanceStats
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderRequest, SystemOneProviderResponse


@runtime_checkable
class ModelManagementCapability(Protocol):
    """Capability contract for providers with dynamic model management."""

    @property
    def supports_model_management(self) -> bool:
        """Return whether management is enabled for this provider instance."""
        ...  # pragma: no cover


@runtime_checkable
class ProviderPerformanceCapability(Protocol):
    """Capability contract for providers that expose runtime performance telemetry."""

    @property
    def supports_performance_stats(self) -> bool:
        """Return whether this provider instance can report performance stats."""
        ...  # pragma: no cover

    async def get_performance_stats(self) -> ProviderPerformanceStats | None:
        """Return the current performance sample, or None if unavailable."""
        ...  # pragma: no cover


@runtime_checkable
class LlamaSwapConfigReadbackCapability(Protocol):
    """Capability contract for providers exposing a llama-swap config snapshot."""

    @property
    def supports_llama_swap_config_readback(self) -> bool:
        """Return whether this provider can query the llama-swap config tool."""
        ...  # pragma: no cover

    async def get_llama_swap_config(self) -> LlamaSwapConfigReadback:
        """Return the current narrow config snapshot or an unavailable result."""
        ...  # pragma: no cover


@runtime_checkable
class LiteLLMCatalogEligibilityCapability(Protocol):
    """Capability contract for providers eligible for LiteLLM input-limit catalog matching.

    Eligibility must be declared explicitly by the adapter/factory that knows
    the real upstream identity; it is never inferred from provider ID, display
    name, or model ID strings.
    """

    @property
    def supports_litellm_catalog(self) -> bool:
        """Return whether this provider instance is eligible for LiteLLM catalog matching."""
        ...  # pragma: no cover


@runtime_checkable
class ProviderDraftModelTestCapability(Protocol):
    """Capability for a provider adapter to return safe draft-test results."""

    async def get_draft_model_test_result(self) -> ProviderDraftModelTestResult:
        """Fetch and safely normalize models for one unsaved draft test."""
        ...  # pragma: no cover


@runtime_checkable
class LlamaSwapCompatibilityCapability(Protocol):
    """Capability for a llama-swap adapter to report version eligibility."""

    @property
    def supports_llama_swap_compatibility(self) -> bool:
        """Return whether this provider instance is a llama-swap upstream."""
        ...  # pragma: no cover

    async def get_llama_swap_compatibility(self) -> LlamaSwapCompatibility:
        """Return version eligibility; expected upstream failures are unknown results, not exceptions."""
        ...  # pragma: no cover


@runtime_checkable
class SystemOneCapability(Protocol):
    """Capability contract for providers that serve typed-decision (System One) requests."""

    async def complete_system_one(self, request: SystemOneProviderRequest) -> SystemOneProviderResponse:
        """Answer typed System One questions with a decision model (stateless, non-streaming).

        Args:
            request: Provider-bound request with media already resolved to bytes

        Returns:
            Structurally valid typed answers; correspondence to the questions is the caller's check

        Raises:
            AppException: If the upstream rejects the request, times out, or returns a malformed body
        """
        ...  # pragma: no cover


@runtime_checkable
class LLMProviderInterface(Protocol):
    """Unified interface for LLM providers.

    This interface combines chat completion and model management capabilities.
    Implementations can support OpenAI-compatible APIs, llama-swap, or other providers.
    """

    async def get_available_models(self) -> list[ProviderModel]:
        """Get available models from the provider.

        Returns:
            List of available models

        Raises:
            AppException: If retrieving models fails
        """
        ...  # pragma: no cover

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletionResult:
        """Handle non-streaming chat completion.

        Args:
            request: Type-safe chat completion request

        Returns:
            Chat completion response

        Raises:
            AppException: If chat completion fails
        """
        ...  # pragma: no cover

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        """Stream ready and starting model snapshots as they change.

        Yields the current ready model IDs and starting entries whenever the
        upstream state changes, with a catalog refresh obligation for initial snapshots and observable
        catalog changes. Providers that do not support dynamic model management should
        return a no-op generator (return immediately without yielding).
        """
        ...  # pragma: no cover

    async def load_model(self, provider_model_id: ProviderModelId, /) -> None:
        """Load a provider-local model for inference.

        Args:
            provider_model_id: The provider-local model ID to load

        Raises:
            AppException: If the model fails to load

        """
        ...  # pragma: no cover

    async def unload_model(self, provider_model_id: ProviderModelId, /) -> None:
        """Unload a provider-local model from inference.

        Args:
            provider_model_id: The provider-local model ID to unload

        Raises:
            AppException: If the model fails to unload

        """
        ...  # pragma: no cover

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: WireModelId | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        """Handle streaming chat completion from provider-bound messages.

        Args:
            messages: Provider-bound messages (media already resolved to bytes)
            model: ProviderModel identifier
            params: Tuning parameters
            model_reference: Client-facing model reference for generation metadata

        Returns:
            Async generator of streaming completion data

        Raises:
            AppException: If streaming completion fails
        """
        ...  # pragma: no cover


@runtime_checkable
class ProviderRequestOptionsCapability(Protocol):
    """Optional provider capability for request-scoped chat-template options."""

    @property
    def supports_provider_request_options(self) -> bool: ...  # pragma: no cover

    stream_chat_with_request_options: Callable[
        [list[ProviderMessage], str, ChatParams, WireModelId | None, ProviderRequestOptions],
        AsyncGenerator[ChatStreamEvent],
    ]


def supports_model_management(provider: LLMProviderInterface) -> bool:
    """Read model-management support through the optional capability contract."""
    return isinstance(provider, ModelManagementCapability) and provider.supports_model_management


def supports_performance_stats(provider: LLMProviderInterface) -> bool:
    """Read performance-stats support through the optional capability contract."""
    return isinstance(provider, ProviderPerformanceCapability) and provider.supports_performance_stats


def supports_litellm_catalog(provider: LLMProviderInterface) -> bool:
    """Read LiteLLM catalog eligibility through the optional capability contract."""
    return isinstance(provider, LiteLLMCatalogEligibilityCapability) and provider.supports_litellm_catalog
