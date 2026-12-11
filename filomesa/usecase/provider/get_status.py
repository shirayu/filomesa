from datetime import UTC, datetime

from filomesa.domain.services.llm_provider import ProviderPerformanceCapability
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.provider_performance import ProviderPerformanceStats
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetProviderStatusUseCaseRequest(UseCaseRequest):
    provider_id: ProviderId


class GetProviderStatusUseCaseResponse(UseCaseResponse):
    provider_id: ProviderId
    supported: bool
    checked_at: datetime
    performance: ProviderPerformanceStats | None


class GetProviderStatusUseCase(BaseUseCase[GetProviderStatusUseCaseRequest, GetProviderStatusUseCaseResponse]):
    """Resolve a provider's runtime performance telemetry.

    Capability absence and telemetry-fetch failure are both normal outcomes
    reported via the response payload, not errors: only provider resolution
    (not found / inactive) follows the existing AppException contract.
    """

    def __init__(self, provider_registry: ProviderRegistryInterface) -> None:
        self._registry = provider_registry

    async def execute(self, request: GetProviderStatusUseCaseRequest) -> GetProviderStatusUseCaseResponse:
        provider = self._registry.get_any(request.provider_id)

        if not isinstance(provider, ProviderPerformanceCapability) or not provider.supports_performance_stats:
            return GetProviderStatusUseCaseResponse(
                provider_id=request.provider_id,
                supported=False,
                checked_at=datetime.now(UTC),
                performance=None,
            )

        performance = await provider.get_performance_stats()
        return GetProviderStatusUseCaseResponse(
            provider_id=request.provider_id,
            supported=True,
            checked_at=datetime.now(UTC),
            performance=performance,
        )
