"""Tests for GetUserSettingUseCase."""

import uuid

import pytest

from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
)
from filomesa.domain.value_objects.model_setting import ModelLabelDefinition, ModelSetting
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings, SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import Timezone
from filomesa.domain.value_objects.user_settings_groups import (
    AttachmentsSettingsGroup,
    ChatSettingsGroup,
    DisplaySettingsGroup,
    ModelRuntimeSettingsGroup,
)
from filomesa.usecase.user_setting_get import (
    GetUserSettingUseCase,
    GetUserSettingUseCaseRequest,
    GetUserSettingUseCaseResponse,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestGetUserSettingUseCase:
    """Test cases for GetUserSettingUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> GetUserSettingUseCase:
        """Create GetUserSettingUseCase instance."""
        return GetUserSettingUseCase(
            uow=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
            pending_retention_seconds=90 * 60,
        )

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_setting(self, user_id: uuid.UUID) -> UserSetting:
        """Sample user setting with model settings."""
        return UserSetting(
            user_id=user_id,
            display=DisplaySettingsGroup(timezone=Timezone.LOCALTIME),
            chat=ChatSettingsGroup(title_generation=ChatTitleGenerationSettings(auto_title_generation_enabled=True)),
            model_runtime=ModelRuntimeSettingsGroup(default_model="gpt-4"),
            model_preferences={
                "mk1:gpt-4:aaaaaaaa": ModelSetting(
                    alias="GPT Four",
                    notes="Best model for complex tasks",
                    label_ids=["ml_quality1"],
                    favorite=True,
                ),
                "mk1:gpt-3.5:bbbbbbbb": ModelSetting(notes="Fast and cheap", label_ids=["ml_fast001"]),
                "mk1:claude-3:cccccccc": ModelSetting(notes=""),
            },
            model_label_definitions={
                "ml_quality1": ModelLabelDefinition(label_id="ml_quality1", name="Quality", icon="heart-pink"),
                "ml_fast001": ModelLabelDefinition(label_id="ml_fast001", name="Fast", icon="heart-green"),
            },
        )

    @pytest.mark.asyncio
    async def test_get_user_setting_with_model_settings_success(
        self,
        use_case: GetUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """Test successful retrieval of user setting with model settings."""
        # Setup - add setting to stub repository
        uow._user_setting_query._settings[user_id] = sample_setting
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, GetUserSettingUseCaseResponse)
        assert result.setting.user_id == user_id
        assert result.setting.model_preferences is not None
        assert len(result.setting.model_preferences) == 3
        assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].notes == "Best model for complex tasks"
        assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].alias == "GPT Four"
        assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_quality1"]
        assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].favorite is True
        assert result.setting.model_preferences["mk1:gpt-3.5:bbbbbbbb"].notes == "Fast and cheap"
        assert result.setting.model_preferences["mk1:claude-3:cccccccc"].notes == ""
        assert result.setting.model_label_definitions is not None
        assert result.setting.model_label_definitions["ml_quality1"].name == "Quality"
        assert result.temporary_attachment_retention_hours == 1

        # Verify UoW transaction closed
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_get_user_setting_no_model_settings(
        self, use_case: GetUserSettingUseCase, uow: StubUnitOfWork, user_id: uuid.UUID
    ) -> None:
        """Test retrieval of user setting without model settings."""
        # Setup
        setting_without_model_prefs = UserSetting(
            user_id=user_id,
            display=DisplaySettingsGroup(timezone=Timezone.UTC),
            chat=ChatSettingsGroup(title_generation=ChatTitleGenerationSettings(auto_title_generation_enabled=False)),
            model_preferences=None,
        )
        uow._user_setting_query._settings[user_id] = setting_without_model_prefs
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.setting.model_preferences is None
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_get_user_setting_not_found_returns_default(
        self, use_case: GetUserSettingUseCase, uow: StubUnitOfWork, user_id: uuid.UUID
    ) -> None:
        """Test that default setting is returned when user setting not found."""
        # Setup - no setting in repository
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify - should return default setting
        assert isinstance(result, GetUserSettingUseCaseResponse)
        assert result.setting.user_id == user_id
        assert result.setting.display.timezone == "localtime"
        assert result.setting.chat.title_generation.auto_title_generation_enabled is True
        assert result.setting.chat.title_generation.title_generation_model_enabled is False
        assert result.setting.chat.title_generation.title_generation_model_id is None
        assert result.setting.model_preferences is None
        assert result.setting.chat.reasoning_effort_default is None
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_get_user_setting_empty_model_settings(
        self, use_case: GetUserSettingUseCase, uow: StubUnitOfWork, user_id: uuid.UUID
    ) -> None:
        """Test retrieval of user setting with empty model settings dict."""
        # Setup
        setting_with_empty_dict = UserSetting(
            user_id=user_id,
            display=DisplaySettingsGroup(timezone=Timezone.LOCALTIME),
            model_preferences={},
        )
        uow._user_setting_query._settings[user_id] = setting_with_empty_dict
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.setting.model_preferences == {}
        assert uow._committed is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "policy,user_enabled,expected_effective",
        [
            (ClientImageResizePolicy.REQUIRED, True, True),
            (ClientImageResizePolicy.REQUIRED, False, True),
            (ClientImageResizePolicy.DISABLED, True, False),
            (ClientImageResizePolicy.DISABLED, False, False),
            (ClientImageResizePolicy.USER_CONFIGURABLE, True, True),
            (ClientImageResizePolicy.USER_CONFIGURABLE, False, False),
        ],
    )
    async def test_get_user_setting_derives_effective_resize(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        policy: ClientImageResizePolicy,
        user_enabled: bool,
        expected_effective: bool,
    ) -> None:
        """Test that effective image resize is derived correctly based on system policy and user choice."""
        setting = UserSetting(
            user_id=user_id, attachments=AttachmentsSettingsGroup(client_image_resize_enabled=user_enabled)
        )
        uow._user_setting_query._settings[user_id] = setting
        use_case = GetUserSettingUseCase(
            uow=uow,
            media_settings=MediaSettings(client_image_resize_policy=policy),
            pending_retention_seconds=24 * 3600,
        )
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        result = await use_case.execute(request)

        assert result.client_image_resize_policy == policy
        assert result.client_image_resize_effective is expected_effective

    @pytest.mark.asyncio
    async def test_get_user_setting_falls_back_to_system_policy_when_stored_policy_is_invalid(
        self,
        use_case: GetUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        """An invalid stored 'delayed' setting under a 'never' system policy falls back, not raises."""
        uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test accesses stub's private field directly
            media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
        )
        setting = UserSetting.model_validate(
            {
                "user_id": user_id,
                "media_cleanup": {"media_cleanup_policy": {"mode": "delayed", "delayed_seconds": 3600}},
            }
        )
        uow._user_setting_query._settings[user_id] = setting
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        result = await use_case.execute(request)

        assert result.media_cleanup_policy_effective.mode == MediaCleanupMode.NEVER

    @pytest.mark.asyncio
    async def test_get_user_setting_returns_client_resize_strategy_from_media_settings(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        media_settings = MediaSettings(
            client_image_resize_max_side_px=1234,
            client_image_resize_max_bytes=456_789,
            client_image_resize_avif_quality_ratio=0.72,
        )
        use_case = GetUserSettingUseCase(
            uow=uow,
            media_settings=media_settings,
            pending_retention_seconds=24 * 3600,
        )

        result = await use_case.execute(GetUserSettingUseCaseRequest(user_id=user_id))

        assert result.client_image_resize_max_side_px == 1234
        assert result.client_image_resize_max_bytes == 456_789
        assert result.client_image_resize_avif_quality_ratio == 0.72

    @pytest.mark.asyncio
    async def test_get_user_setting_returns_user_chat_model_view_defaults(
        self,
        use_case: GetUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(GetUserSettingUseCaseRequest(user_id=user_id))

        assert result.setting.chat.chat_model_view.grouping_mode == "none"
        assert result.setting.chat.chat_model_view.filter_sort_state.version == 7

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "pending_retention_seconds,expected_hours",
        [
            (1, 1),
            (3599, 1),
            (3600, 1),
            (5400, 1),
            (7200, 2),
        ],
    )
    async def test_get_user_setting_returns_retention_hours(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        pending_retention_seconds: int,
        expected_hours: int,
    ) -> None:
        use_case = GetUserSettingUseCase(
            uow=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
            pending_retention_seconds=pending_retention_seconds,
        )
        request = GetUserSettingUseCaseRequest(user_id=user_id)

        result = await use_case.execute(request)

        assert result.temporary_attachment_retention_hours == expected_hours
