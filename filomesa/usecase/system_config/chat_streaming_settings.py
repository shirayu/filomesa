"""Use case for updating database-owned chat streaming settings."""

from __future__ import annotations

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import ChatStreamingSettings, SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateChatStreamingSettingsUseCaseRequest(UseCaseRequest):
    """Request payload for updating chat streaming settings."""

    chat_streaming: ChatStreamingSettings


class UpdateChatStreamingSettingsUseCaseResponse(UseCaseResponse):
    """Response payload for updated system configuration."""

    config: SystemConfig


class UpdateChatStreamingSettingsUseCase(
    BaseUseCase[UpdateChatStreamingSettingsUseCaseRequest, UpdateChatStreamingSettingsUseCaseResponse],
):
    """Persist database-owned chat streaming settings."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(
        self,
        request: UpdateChatStreamingSettingsUseCaseRequest,
    ) -> UpdateChatStreamingSettingsUseCaseResponse:
        """Update only the chat streaming region."""
        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"chat_streaming": request.chat_streaming})
            updated_config = await persist_config(self._uow, config)
            return UpdateChatStreamingSettingsUseCaseResponse(config=updated_config)
