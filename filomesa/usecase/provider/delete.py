from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.provider_config_domain_service import ProviderConfigDomainService
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class DeleteProviderUseCaseRequest(UseCaseRequest):
    provider_id: ProviderId


class DeleteProviderUseCaseResponse(UseCaseResponse):
    success: bool


class DeleteProviderUseCase(BaseUseCase[DeleteProviderUseCaseRequest, DeleteProviderUseCaseResponse]):
    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        provider_registry: ProviderRegistryInterface,
        provider_model_list_cache: ProviderModelListCacheInterface | None = None,
    ) -> None:
        self._uow = unit_of_work
        self._registry = provider_registry
        self._provider_model_list_cache = provider_model_list_cache

    async def execute(self, request: DeleteProviderUseCaseRequest) -> DeleteProviderUseCaseResponse:
        async with self._uow:
            provider_service = ProviderConfigDomainService(
                self._uow.provider_config_query,
                self._uow.provider_config_command,
            )
            existing = await provider_service.get_by_id(request.provider_id)
            if existing is None:
                raise AppException(ProviderErrorCode.PROVIDER_NOT_FOUND, "Provider not found")

            await self._uow.user_setting_command.clear_default_model_for_provider(request.provider_id)
            await provider_service.delete(request.provider_id)
            await self._uow.commit()

        # Sync to runtime registry after successful commit
        self._registry.unregister(request.provider_id)
        if self._provider_model_list_cache is not None:
            self._provider_model_list_cache.invalidate(request.provider_id)

        return DeleteProviderUseCaseResponse(success=True)
