"""Use case for updating media settings."""

from __future__ import annotations

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import MediaSettings, SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateMediaSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating media settings."""

    media: MediaSettings


class UpdateMediaSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated system configuration."""

    config: SystemConfig


class UpdateMediaSettingsUseCase(
    BaseUseCase[UpdateMediaSettingsUseCaseRequest, UpdateMediaSettingsUseCaseResponse],
):
    """Use case for updating media settings."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        """Initialize use case with unit of work dependency."""
        self._uow = unit_of_work

    async def execute(self, request: UpdateMediaSettingsUseCaseRequest) -> UpdateMediaSettingsUseCaseResponse:
        """Execute the use case."""
        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"media": request.media})
            updated_config = await persist_config(self._uow, config)
            return UpdateMediaSettingsUseCaseResponse(config=updated_config)
