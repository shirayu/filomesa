"""Shared fixtures for user setting API endpoint tests."""

from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_export import ChatExportSettings
from filomesa.domain.value_objects.chat_session_display import ChatSessionDisplaySettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.model_setting import ModelLabelDefinition, ModelLabelGroupDefinition, ModelSetting
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import (
    ChatExportFormat,
    ChatExportScope,
    SessionOpenScrollPosition,
    Timezone,
)
from filomesa.domain.value_objects.user_settings_groups import (
    ChatSettingsGroup,
    DisplaySettingsGroup,
    ModelRuntimeSettingsGroup,
)
from filomesa.usecase.user_setting_get import GetUserSettingUseCase
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase


@pytest.fixture
def sample_setting(sample_user: User) -> UserSetting:
    """Return a populated user setting object."""
    assert sample_user.id is not None
    user_id = sample_user.id

    return UserSetting(
        user_id=user_id,
        display=DisplaySettingsGroup(timezone=Timezone.UTC),
        chat=ChatSettingsGroup(
            title_generation=ChatTitleGenerationSettings(
                auto_title_generation_enabled=False,
                auto_title_generation_prompt="title prompt",
                auto_multiple_title_generation_prompt="multi title prompt",
            ),
            export=ChatExportSettings(
                chat_export_format=ChatExportFormat.JSON,
                chat_export_scope=ChatExportScope.ACTIVE_PATH,
            ),
            composer_text_draft_persistence_enabled=False,
            session_display=ChatSessionDisplaySettings(
                session_open_scroll_position=SessionOpenScrollPosition.BOTTOM,
                show_session_message_count=True,
                show_session_preview=False,
            ),
        ),
        model_runtime=ModelRuntimeSettingsGroup(default_model="mixtral"),
        model_preferences={"mk1:mixtral:aaaaaaaa": ModelSetting(notes="memo", favorite=True, label_ids=["ml_fav001"])},
        model_label_definitions={
            "ml_fav001": ModelLabelDefinition(
                label_id="ml_fav001", name="Favorite", icon="star", group_id="mlg_general"
            )
        },
        model_label_group_definitions={
            "mlg_general": ModelLabelGroupDefinition(group_id="mlg_general", name="General", color="#22c55e")
        },
    )


@pytest.fixture
def mock_get_usecase() -> AsyncMock:
    """Mock GetUserSettingUseCase."""
    return AsyncMock(spec=GetUserSettingUseCase)


@pytest.fixture
def mock_update_usecase() -> AsyncMock:
    """Mock UpdateUserSettingUseCase."""
    return AsyncMock(spec=UpdateUserSettingUseCase)
