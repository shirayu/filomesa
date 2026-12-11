"""Read-only llama-swap configuration readback use case."""

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llama_swap_recommendation import build_llama_swap_recommendation
from filomesa.domain.services.llm_provider import LlamaSwapConfigReadbackCapability
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigReadback,
    LlamaSwapConfigValueState,
    LlamaSwapHealthCheckTimeout,
    LlamaSwapReadbackStatus,
    LlamaSwapReadbackUnavailableReason,
    LlamaSwapSendLoadingState,
)
from filomesa.domain.value_objects.provider_recommendation import LlamaSwapRecommendation
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetLlamaSwapConfigUseCaseRequest(UseCaseRequest):
    """Request for a provider's narrow llama-swap configuration snapshot."""

    provider_id: ProviderId


class GetLlamaSwapConfigUseCaseResponse(UseCaseResponse):
    """Response containing the provider's typed readback result."""

    config: LlamaSwapConfigReadback
    recommendation: LlamaSwapRecommendation


def _unsupported_result() -> LlamaSwapConfigReadback:
    return LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.UNAVAILABLE,
        reason=LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION,
        health_check_timeout=LlamaSwapHealthCheckTimeout(state=LlamaSwapConfigValueState.UNAVAILABLE),
        global_send_loading_state=LlamaSwapSendLoadingState(state=LlamaSwapConfigValueState.UNAVAILABLE),
    )


class GetLlamaSwapConfigUseCase(BaseUseCase[GetLlamaSwapConfigUseCaseRequest, GetLlamaSwapConfigUseCaseResponse]):
    """Resolve an optional provider-specific readback capability."""

    def __init__(
        self,
        provider_registry: ProviderRegistryInterface,
        unit_of_work: UnitOfWorkInterface | None = None,
    ) -> None:
        self._registry = provider_registry
        self._uow = unit_of_work

    async def _get_saved_stream_timeout(self, provider_id: ProviderId) -> int | None:
        if self._uow is None:
            return None
        async with self._uow:
            provider = await self._uow.provider_config_readback_query.get_by_id(provider_id)
            return None if provider is None else provider.stream_model_load_timeout_seconds

    async def execute(self, request: GetLlamaSwapConfigUseCaseRequest) -> GetLlamaSwapConfigUseCaseResponse:
        provider = self._registry.get_any(request.provider_id)
        if not isinstance(provider, LlamaSwapConfigReadbackCapability):
            config = _unsupported_result()
            stream_timeout = await self._get_saved_stream_timeout(request.provider_id)
            return GetLlamaSwapConfigUseCaseResponse(
                config=config,
                recommendation=build_llama_swap_recommendation(stream_timeout, config),
            )
        if not provider.supports_llama_swap_config_readback:
            config = _unsupported_result()
            stream_timeout = await self._get_saved_stream_timeout(request.provider_id)
            return GetLlamaSwapConfigUseCaseResponse(
                config=config,
                recommendation=build_llama_swap_recommendation(stream_timeout, config),
            )
        config = await provider.get_llama_swap_config()
        stream_timeout = await self._get_saved_stream_timeout(request.provider_id)
        return GetLlamaSwapConfigUseCaseResponse(
            config=config,
            recommendation=build_llama_swap_recommendation(stream_timeout, config),
        )
