from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.provider_config_domain_service import ProviderConfigDomainService
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ListProvidersUseCaseRequest(UseCaseRequest):
    include_inactive: bool = True


class ListProvidersUseCaseResponse(UseCaseResponse):
    providers: list[ProviderConfig]


class ListProvidersUseCase(BaseUseCase[ListProvidersUseCaseRequest, ListProvidersUseCaseResponse]):
    def __init__(self, unit_of_work: UnitOfWorkInterface) -> None:
        self._uow = unit_of_work

    async def execute(self, request: ListProvidersUseCaseRequest) -> ListProvidersUseCaseResponse:
        async with self._uow:
            provider_service = ProviderConfigDomainService(
                self._uow.provider_config_query,
                self._uow.provider_config_command,
            )
            if request.include_inactive:
                providers = await provider_service.list_all()
            else:
                providers = await provider_service.list_active()

        return ListProvidersUseCaseResponse(providers=providers)
