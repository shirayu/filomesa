"""Use cases for chat export and import limit settings."""

from __future__ import annotations

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import ExportLimitSettings, SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateExportLimitSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating export and import limits."""

    export: ExportLimitSettings


class UpdateExportLimitSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated export and import limits."""

    config: SystemConfig


class UpdateExportLimitSettingsUseCase(
    BaseUseCase[UpdateExportLimitSettingsUseCaseRequest, UpdateExportLimitSettingsUseCaseResponse],
):
    """Persist database-owned chat archive transfer limits."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(
        self, request: UpdateExportLimitSettingsUseCaseRequest
    ) -> UpdateExportLimitSettingsUseCaseResponse:
        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"export": request.export})
            updated_config = await persist_config(self._uow, config)
            return UpdateExportLimitSettingsUseCaseResponse(config=updated_config)
