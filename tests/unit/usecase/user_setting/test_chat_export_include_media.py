"""Tests for the chat export include-media setting contract."""

import uuid

import pytest

from filomesa.domain.value_objects.chat_export import ChatExportSettings
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase, UpdateUserSettingUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
@pytest.mark.parametrize("include_media", [True, False])
async def test_update_chat_export_include_media_round_trips(include_media: bool) -> None:
    """The ZIP-export media toggle is accepted and persisted by the use case."""
    use_case = UpdateUserSettingUseCase(
        unit_of_work=StubUnitOfWork(),
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=uuid.uuid4(),
            export=ChatExportSettings(chat_export_include_media=include_media),
        ),
    )

    assert result.setting.chat.export.chat_export_include_media is include_media


@pytest.mark.asyncio
async def test_chat_export_include_media_defaults_to_false() -> None:
    """A user with no stored setting defaults to media excluded."""
    use_case = UpdateUserSettingUseCase(
        unit_of_work=StubUnitOfWork(),
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(user_id=uuid.uuid4()),
    )

    assert result.setting.chat.export.chat_export_include_media is False
