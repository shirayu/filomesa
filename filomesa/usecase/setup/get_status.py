"""Setup status use case: exposes only installation status, nothing claim-related."""

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetSetupStatusUseCaseRequest(UseCaseRequest):
    """Empty request; setup status has no caller-supplied parameters."""


class GetSetupStatusUseCaseResponse(UseCaseResponse):
    installation_status: InstallationStatus


class GetSetupStatusUseCase(BaseUseCase[GetSetupStatusUseCaseRequest, GetSetupStatusUseCaseResponse]):
    """Read the installation status without exposing claim existence or attempts."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(self, request: GetSetupStatusUseCaseRequest) -> GetSetupStatusUseCaseResponse:
        async with self._uow:
            state = await self._uow.installation.get()
            await self._uow.commit()
        status = state.status if state is not None else InstallationStatus.PENDING
        return GetSetupStatusUseCaseResponse(installation_status=status)


__all__ = [
    "GetSetupStatusUseCase",
    "GetSetupStatusUseCaseRequest",
    "GetSetupStatusUseCaseResponse",
]
