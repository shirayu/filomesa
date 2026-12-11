"""Tests for database-owned chat streaming settings."""

import pytest

from filomesa.domain.value_objects.system_config import ChatStreamingSettings, SystemConfig
from filomesa.usecase.system_config import (
    UpdateChatStreamingSettingsUseCase,
    UpdateChatStreamingSettingsUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_update_chat_streaming_settings_persists_only_the_chat_region() -> None:
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(chat_streaming=ChatStreamingSettings(abort_persist_timeout_seconds=5))

    response = await UpdateChatStreamingSettingsUseCase(uow).execute(
        UpdateChatStreamingSettingsUseCaseRequest(
            chat_streaming=ChatStreamingSettings(abort_persist_timeout_seconds=17),
        )
    )

    assert response.config.chat_streaming.abort_persist_timeout_seconds == 17
    assert uow._system_config._config is not None
    assert uow._system_config._config.chat_streaming.abort_persist_timeout_seconds == 17
    assert uow._committed is True
