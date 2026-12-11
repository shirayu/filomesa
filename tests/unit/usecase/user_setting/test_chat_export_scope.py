"""Tests for the chat export scope setting contract."""

import uuid

import pytest

from filomesa.domain.value_objects.chat_export import ChatExportSettings
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting_enums import ChatExportScope
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase, UpdateUserSettingUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", list(ChatExportScope))
async def test_update_chat_export_scope_round_trips(scope: ChatExportScope) -> None:
    """Both closed scope values are accepted and persisted by the use case."""
    use_case = UpdateUserSettingUseCase(
        unit_of_work=StubUnitOfWork(),
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(user_id=uuid.uuid4(), export=ChatExportSettings(chat_export_scope=scope)),
    )

    assert result.setting.chat.export.chat_export_scope == scope.value
