"""Use case for updating LLM provider settings."""

from __future__ import annotations

from pydantic import SecretStr

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.system_config import ApiKeyUpdateMode, SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class LlmProviderApiKeyUpdate(UseCaseRequest):
    """Update intent for the LLM provider API key."""

    mode: ApiKeyUpdateMode
    value: str | None = None


class UpdateLlmProviderSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating LLM provider settings."""

    provider_type: str
    base_url: str
    api_key: LlmProviderApiKeyUpdate
    timeout_seconds: DurationSeconds
    model_management_url: str


class UpdateLlmProviderSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated system configuration."""

    config: SystemConfig


class UpdateLlmProviderSettingsUseCase(
    BaseUseCase[UpdateLlmProviderSettingsUseCaseRequest, UpdateLlmProviderSettingsUseCaseResponse],
):
    """Use case for updating LLM provider settings."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        """Initialize use case with unit of work dependency."""
        self._uow = unit_of_work

    async def execute(
        self, request: UpdateLlmProviderSettingsUseCaseRequest
    ) -> UpdateLlmProviderSettingsUseCaseResponse:
        """Execute the use case."""
        async with self._uow:
            current_config = await load_current_config(self._uow)

            if request.api_key.mode == ApiKeyUpdateMode.SET:
                api_key = SecretStr(request.api_key.value) if request.api_key.value is not None else None
            elif request.api_key.mode == ApiKeyUpdateMode.CLEAR:
                api_key = None
            else:
                api_key = current_config.llm_provider.api_key

            llm_provider = current_config.llm_provider.model_copy(
                update={
                    "provider_type": request.provider_type,
                    "base_url": request.base_url,
                    "api_key": api_key,
                    "timeout_seconds": request.timeout_seconds,
                    "model_management_url": request.model_management_url,
                }
            )
            config = current_config.model_copy(update={"llm_provider": llm_provider})
            updated_config = await persist_config(self._uow, config)
            return UpdateLlmProviderSettingsUseCaseResponse(config=updated_config)
