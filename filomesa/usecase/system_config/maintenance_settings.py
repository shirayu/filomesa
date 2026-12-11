"""Use case for updating database-owned maintenance execution settings."""

from __future__ import annotations

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateMaintenanceSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating maintenance execution settings."""

    maintenance: MaintenanceExecutionSettings


class UpdateMaintenanceSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated system configuration."""

    config: SystemConfig


class UpdateMaintenanceSettingsUseCase(
    BaseUseCase[UpdateMaintenanceSettingsUseCaseRequest, UpdateMaintenanceSettingsUseCaseResponse],
):
    """Persist database-owned maintenance execution settings."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(
        self,
        request: UpdateMaintenanceSettingsUseCaseRequest,
    ) -> UpdateMaintenanceSettingsUseCaseResponse:
        """Update only the maintenance execution region."""
        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"maintenance": request.maintenance})
            updated_config = await persist_config(self._uow, config)
            return UpdateMaintenanceSettingsUseCaseResponse(config=updated_config)
