"""Use case for retrieving system configuration."""

from __future__ import annotations

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetSystemConfigUseCaseRequest(UseCaseRequest):
    """Request payload for retrieving system configuration."""

    require_existing: bool = False


class GetSystemConfigUseCaseResponse(UseCaseResponse):
    """Response payload containing the current system configuration."""

    config: SystemConfig


class GetSystemConfigUseCase(
    BaseUseCase[GetSystemConfigUseCaseRequest, GetSystemConfigUseCaseResponse],
):
    """Use case for retrieving system configuration."""

    def __init__(self, uow: UnitOfWorkInterface):
        """Initialize use case with unit of work dependency."""
        self._uow = uow

    async def execute(self, request: GetSystemConfigUseCaseRequest) -> GetSystemConfigUseCaseResponse:  # noqa: D401, ARG002
        """Execute the use case."""
        async with self._uow:
            try:
                config = await self._uow.system_config.get()
            except Exception as exc:  # noqa: BLE001 - repository errors mapped to AppException
                raise AppException(ServerErrorCode.INTERNAL_ERROR, "failed to load system configuration") from exc

            if config is None and request.require_existing:
                raise AppException(
                    ServerErrorCode.CONFIGURATION_ERROR,
                    "system configuration not found in database",
                )
            if config is None:
                config = SystemConfig()

            await self._uow.commit()

            return GetSystemConfigUseCaseResponse(config=config)
