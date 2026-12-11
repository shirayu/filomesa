"""Use case for updating LiteLLM catalog settings."""

from __future__ import annotations

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import (
    LiteLLMCatalogSettings,
    SystemConfig,
    find_litellm_catalog_fetch_url_violation,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateLlmCatalogSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating LiteLLM catalog settings."""

    llm_catalog: LiteLLMCatalogSettings


class UpdateLlmCatalogSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated system configuration."""

    config: SystemConfig


class UpdateLlmCatalogSettingsUseCase(
    BaseUseCase[UpdateLlmCatalogSettingsUseCaseRequest, UpdateLlmCatalogSettingsUseCaseResponse],
):
    """Use case for updating LiteLLM catalog settings."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        """Initialize use case with unit of work dependency."""
        self._uow = unit_of_work

    async def execute(self, request: UpdateLlmCatalogSettingsUseCaseRequest) -> UpdateLlmCatalogSettingsUseCaseResponse:
        """Execute the use case."""
        violation = find_litellm_catalog_fetch_url_violation(request.llm_catalog.fetch_url)
        if violation is not None:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(violation))

        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"llm_catalog": request.llm_catalog})
            updated_config = await persist_config(self._uow, config)
            return UpdateLlmCatalogSettingsUseCaseResponse(config=updated_config)
