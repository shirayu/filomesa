"""Use case for unloading a model in a configured provider."""

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.model_lease_uow import UnloadModelLeaseUnitOfWorkInterface
from filomesa.domain.services.llm_provider import supports_model_management
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseProviderFailureState
from filomesa.usecase.chat.provider_resolution import validated_model_identifier
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class UnloadModelUseCaseRequest(UseCaseRequest):
    """Request for unloading a model."""

    model_identifier: ModelIdentifier


class UnloadModelUseCaseResponse(UseCaseResponse):
    """Response for unloading a model.

    ``blocked_by_active_lease`` distinguishes the reject-without-provider-call
    outcome from an actual provider unload, per runtime-contract.json
    ``acquire-before-unload``: this use case never calls the provider when an
    active lease still exists for the model.
    """

    success: bool
    model_id: WireModelId
    blocked_by_active_lease: bool


class UnloadModelUseCase(BaseUseCase[UnloadModelUseCaseRequest, UnloadModelUseCaseResponse]):
    """Guard explicit provider unload behind the shared model-scoped lease coordination.

    Owns the sole provider-control path for zero-active-lease unload and
    explicit unload/failure per the model-lease operation ownership table.
    Acquire, reacquire, and scheduler keep-alive share the same
    model-scoped coordination key, so this use case must hold the lock for
    the full active-lease check plus provider call to prevent another
    worker's lease commit from racing an in-flight unload.
    """

    def __init__(
        self,
        *,
        uow: UnloadModelLeaseUnitOfWorkInterface,
        provider_registry: ProviderRegistryInterface,
    ) -> None:
        self._uow = uow
        self._provider_registry = provider_registry

    async def execute(self, request: UnloadModelUseCaseRequest) -> UnloadModelUseCaseResponse:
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

        async with self._uow:
            async with self._uow.model_lease_coordination.lock(identifier):
                still_active = await self._uow.model_lease_scheduler_query.has_active_lease(identifier)
                if still_active:
                    await self._uow.commit()
                    return UnloadModelUseCaseResponse(
                        success=False,
                        model_id=identifier.to_wire_value(),
                        blocked_by_active_lease=True,
                    )

                provider_model_id = identifier.provider_model_id
                try:
                    await provider.unload_model(provider_model_id)
                except AppException:
                    await self._uow.model_lease_provider_failure.set_failure(
                        model_identifier=identifier,
                        state=ModelLeaseProviderFailureState.UNLOAD_FAILED,
                    )
                    await self._uow.commit()
                    raise
                await self._uow.model_lease_provider_failure.clear_failure(identifier)
                await self._uow.commit()

        return UnloadModelUseCaseResponse(
            success=True,
            model_id=identifier.to_wire_value(),
            blocked_by_active_lease=False,
        )
