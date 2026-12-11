"""Use case for updating model selector settings."""

from __future__ import annotations

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateModelSelectorSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating model selector settings."""

    model_selector: ModelSelectorSettings


class UpdateModelSelectorSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated system configuration."""

    config: SystemConfig


class UpdateModelSelectorSettingsUseCase(
    BaseUseCase[UpdateModelSelectorSettingsUseCaseRequest, UpdateModelSelectorSettingsUseCaseResponse],
):
    """Use case for updating model selector settings."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        """Initialize use case with unit of work dependency."""
        self._uow = unit_of_work

    async def execute(
        self, request: UpdateModelSelectorSettingsUseCaseRequest
    ) -> UpdateModelSelectorSettingsUseCaseResponse:
        """Execute the use case."""
        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"model_selector": request.model_selector})
            updated_config = await persist_config(self._uow, config)
            return UpdateModelSelectorSettingsUseCaseResponse(config=updated_config)
