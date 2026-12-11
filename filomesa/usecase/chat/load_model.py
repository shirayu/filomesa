"""Use case for loading a model in a configured provider."""

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import supports_model_management
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.provider_resolution import validated_model_identifier
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class LoadModelUseCaseRequest(UseCaseRequest):
    """Request for loading a model."""

    model_identifier: ModelIdentifier


class LoadModelUseCaseResponse(UseCaseResponse):
    """Response for loading a model."""

    success: bool
    model_id: WireModelId


class LoadModelUseCase(BaseUseCase[LoadModelUseCaseRequest, LoadModelUseCaseResponse]):
    """Use case for loading a model in a configured provider."""

    def __init__(self, provider_registry: ProviderRegistryInterface):
        """Initialize with the provider registry."""
        self._provider_registry = provider_registry

    async def execute(self, request: LoadModelUseCaseRequest) -> LoadModelUseCaseResponse:
        """Execute the load model use case.

        Args:
            request: The load model request

        Returns:
            The response with success status

        Raises:
            AppException: If the model fails to load
        """
        identifier = request.model_identifier
        resolved_identifier = validated_model_identifier(
            await self._provider_registry.resolve_identifier_async(identifier)
        )
        if resolved_identifier is not None:
            identifier = resolved_identifier
            provider = self._provider_registry.get(identifier.provider_id)
        else:
            provider = await self._provider_registry.resolve_async(identifier)
        if not supports_model_management(provider):
            raise AppException(
                ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED,
                context={"provider_id": identifier.provider_id},
            )
        provider_model_id = identifier.provider_model_id
        await provider.load_model(provider_model_id)
        return LoadModelUseCaseResponse(success=True, model_id=identifier.to_wire_value())
