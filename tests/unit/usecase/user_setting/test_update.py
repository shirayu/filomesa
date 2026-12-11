"""Tests for UpdateUserSettingUseCase core update, resize policy, and error handling."""

import uuid

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_model_view import ChatModelGroupingMode, ChatModelViewSettings
from filomesa.domain.value_objects.chat_parameter_view import ChatParameterViewSettings
from filomesa.domain.value_objects.chat_params import ChatParameterKey
from filomesa.domain.value_objects.chat_session_display import ChatSessionDisplaySettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.reasoning_effort import UserReasoningEffort
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import SessionOpenScrollPosition, Timezone
from filomesa.domain.value_objects.user_settings_groups import (
    AttachmentsSettingsGroup,
    ChatSettingsGroup,
    DisplaySettingsGroup,
    ModelRuntimeSettingsGroup,
)
from filomesa.usecase.user_setting_update import (
    UpdateUserSettingUseCase,
    UpdateUserSettingUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.stubs.user_setting_repositories import (
    StubUserSettingCommandRepository,
    StubUserSettingQueryRepository,
)


class FailingUserSettingCommandRepository(StubUserSettingCommandRepository):
    """Command repository that always raises a ValueError when persisting."""

    def __init__(self, query_repo: StubUserSettingQueryRepository, error: ValueError):
        super().__init__(query_repo)
        self._error = error

    async def upsert(self, setting: UserSetting) -> UserSetting:
        raise self._error


class TestUpdateUserSettingUseCase:
    """Test cases for UpdateUserSettingUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> UpdateUserSettingUseCase:
        """Create UpdateUserSettingUseCase instance."""
        return UpdateUserSettingUseCase(
            unit_of_work=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
            pending_retention_seconds=24 * 3600,
        )

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_setting(self, user_id: uuid.UUID) -> UserSetting:
        """Sample user setting."""
        return UserSetting(
            user_id=user_id,
            display=DisplaySettingsGroup(timezone=Timezone.LOCALTIME),
            chat=ChatSettingsGroup(title_generation=ChatTitleGenerationSettings(auto_title_generation_enabled=True)),
            model_runtime=ModelRuntimeSettingsGroup(default_model="gpt-4"),
        )

    @pytest.mark.asyncio
    async def test_update_user_setting_persists_chat_model_view(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        view = ChatModelViewSettings(grouping_mode=ChatModelGroupingMode.PROVIDER)
        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id, chat_model_view=view))

        assert result.setting.chat.chat_model_view.grouping_mode == ChatModelGroupingMode.PROVIDER

    @pytest.mark.asyncio
    async def test_update_user_setting_rejects_explicit_null_chat_model_view(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        request = UpdateUserSettingUseCaseRequest(user_id=user_id, chat_model_view=None)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code is ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_update_user_setting_persists_pinned_parameter_order(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        view = ChatParameterViewSettings(pinned_parameters=[ChatParameterKey.SEED, ChatParameterKey.TEMPERATURE])
        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id, chat_parameter_view=view))

        assert result.setting.chat.chat_parameter_view.pinned_parameters == [
            ChatParameterKey.SEED,
            ChatParameterKey.TEMPERATURE,
        ]

    @pytest.mark.asyncio
    async def test_update_user_setting_empty_array_clears_pinned_parameters(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                chat_parameter_view=ChatParameterViewSettings(pinned_parameters=[ChatParameterKey.SEED])
            ),
        )

        request = UpdateUserSettingUseCaseRequest(
            user_id=user_id, chat_parameter_view=ChatParameterViewSettings(pinned_parameters=[])
        )
        result = await use_case.execute(request)

        assert result.setting.chat.chat_parameter_view.pinned_parameters == []

    @pytest.mark.asyncio
    async def test_update_user_setting_omitted_chat_parameter_view_preserves_existing_value(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                chat_parameter_view=ChatParameterViewSettings(pinned_parameters=[ChatParameterKey.SEED])
            ),
        )

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, timezone=Timezone.UTC)
        result = await use_case.execute(request)

        assert request.is_field_set("chat_parameter_view") is False
        assert result.setting.chat.chat_parameter_view.pinned_parameters == [ChatParameterKey.SEED]

    @pytest.mark.asyncio
    async def test_update_chat_parameter_view_without_history_range_pinned_keeps_saved_pin(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(chat_parameter_view=ChatParameterViewSettings(history_range_pinned=True)),
        )

        request = UpdateUserSettingUseCaseRequest.model_validate(
            {"user_id": user_id, "chat_parameter_view": {"pinned_parameters": ["seed"]}}
        )
        result = await use_case.execute(request)

        assert result.setting.chat.chat_parameter_view.pinned_parameters == [ChatParameterKey.SEED]
        assert result.setting.chat.chat_parameter_view.history_range_pinned is True

    @pytest.mark.asyncio
    async def test_update_chat_parameter_view_explicit_history_range_pinned_false_clears_pin(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(chat_parameter_view=ChatParameterViewSettings(history_range_pinned=True)),
        )

        request = UpdateUserSettingUseCaseRequest.model_validate(
            {"user_id": user_id, "chat_parameter_view": {"history_range_pinned": False}}
        )
        result = await use_case.execute(request)

        assert result.setting.chat.chat_parameter_view.history_range_pinned is False

    @pytest.mark.asyncio
    async def test_update_user_setting_rejects_explicit_null_chat_parameter_view(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        request = UpdateUserSettingUseCaseRequest(user_id=user_id, chat_parameter_view=None)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code is ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    @pytest.mark.parametrize("value", list(UserReasoningEffort))
    async def test_update_user_setting_round_trips_reasoning_effort_default(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
        value: UserReasoningEffort,
    ) -> None:
        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(user_id=user_id, reasoning_effort_default=value)
        )

        assert result.setting.chat.reasoning_effort_default == value.value

    @pytest.mark.asyncio
    async def test_update_user_setting_explicit_null_clears_reasoning_effort_default(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id, chat=ChatSettingsGroup(reasoning_effort_default=UserReasoningEffort.HIGH)
        )

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, reasoning_effort_default=None)
        result = await use_case.execute(request)

        assert request.is_field_set("reasoning_effort_default") is True
        assert result.setting.chat.reasoning_effort_default is None

    @pytest.mark.asyncio
    async def test_update_user_setting_returns_client_resize_strategy_from_media_settings(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        use_case = UpdateUserSettingUseCase(
            unit_of_work=uow,
            media_settings=MediaSettings(
                client_image_resize_max_side_px=1234,
                client_image_resize_max_bytes=456_789,
                client_image_resize_avif_quality_ratio=0.72,
            ),
            pending_retention_seconds=24 * 3600,
        )

        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id))

        assert result.client_image_resize_max_side_px == 1234
        assert result.client_image_resize_max_bytes == 456_789
        assert result.client_image_resize_avif_quality_ratio == 0.72

    @pytest.mark.asyncio
    async def test_update_long_text_paste_threshold(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        request = UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            long_text_paste_auto_attach_threshold_bytes=4096,
        )

        result = await use_case.execute(request)

        assert result.setting.attachments.long_text_paste_auto_attach_threshold_bytes == 4096

    @pytest.mark.asyncio
    async def test_update_long_text_paste_threshold_to_null_disables(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            attachments=AttachmentsSettingsGroup(long_text_paste_auto_attach_threshold_bytes=4096),
        )
        request = UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            long_text_paste_auto_attach_threshold_bytes=None,
        )

        result = await use_case.execute(request)

        assert request.is_field_set("long_text_paste_auto_attach_threshold_bytes") is True
        assert result.setting.attachments.long_text_paste_auto_attach_threshold_bytes is None

    def test_update_long_text_paste_threshold_rejects_zero(self, user_id: uuid.UUID) -> None:
        with pytest.raises(ValidationError):
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                long_text_paste_auto_attach_threshold_bytes=0,
            )

    @pytest.mark.asyncio
    @pytest.mark.parametrize("position", [SessionOpenScrollPosition.TOP, SessionOpenScrollPosition.BOTTOM])
    async def test_update_session_open_scroll_position_round_trips(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
        position: SessionOpenScrollPosition,
    ) -> None:
        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                session_display=ChatSessionDisplaySettings(session_open_scroll_position=position),
            )
        )

        assert result.setting.chat.session_display.session_open_scroll_position == position.value

    @pytest.mark.asyncio
    async def test_update_session_open_scroll_position_preserves_existing_value_when_omitted(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                session_display=ChatSessionDisplaySettings(
                    session_open_scroll_position=SessionOpenScrollPosition.BOTTOM
                ),
            )
        )

        request = UpdateUserSettingUseCaseRequest(user_id=user_id)
        result = await use_case.execute(request)

        assert request.is_field_set("session_display") is False
        assert (
            result.setting.chat.session_display.session_open_scroll_position == SessionOpenScrollPosition.BOTTOM.value
        )

    @pytest.mark.asyncio
    async def test_update_session_display_settings_round_trip(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                session_display=ChatSessionDisplaySettings(
                    show_session_message_count=True,
                    show_session_preview=False,
                ),
            )
        )

        assert result.setting.chat.session_display.show_session_message_count is True
        assert result.setting.chat.session_display.show_session_preview is False

    @pytest.mark.asyncio
    async def test_update_session_display_settings_preserves_existing_values_when_omitted(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            chat=ChatSettingsGroup(
                session_display=ChatSessionDisplaySettings(show_session_message_count=True, show_session_preview=True)
            ),
        )

        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id))

        assert result.setting.chat.session_display.show_session_message_count is True
        assert result.setting.chat.session_display.show_session_preview is True

    @pytest.mark.asyncio
    async def test_update_model_settings_value_error(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """ValueError raised by repository should be converted to AppException."""
        uow._user_setting_query._settings[user_id] = sample_setting
        failing_command = FailingUserSettingCommandRepository(uow._user_setting_query, ValueError("write failure"))
        uow._user_setting_command = failing_command

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, timezone=Timezone.UTC)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception = exc_info.value
        assert exception.error_code == ServerErrorCode.INTERNAL_ERROR
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_update_user_setting_rejects_user_id_change(
        self, use_case: UpdateUserSettingUseCase, uow: StubUnitOfWork, user_id: uuid.UUID
    ) -> None:
        """Attempting to change user_id should raise validation error."""
        other_user_id = uuid.UUID("00000000-0000-0000-0000-0000000000ff")
        existing_setting = UserSetting(user_id=other_user_id)
        uow._user_setting_query._settings[user_id] = existing_setting

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, timezone=Timezone.UTC)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception: AppException = exc_info.value
        assert exception.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_update_forced_policy_keeps_saved_value(self, uow: StubUnitOfWork, user_id: uuid.UUID) -> None:
        """Test that user's choice is saved even under forced policy, and takes effect when configurable again."""
        # 1. Start with REQUIRED policy, save user choice client_image_resize_enabled=False
        use_case_required = UpdateUserSettingUseCase(
            unit_of_work=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.REQUIRED),
            pending_retention_seconds=24 * 3600,
        )
        request = UpdateUserSettingUseCaseRequest(user_id=user_id, client_image_resize_enabled=False)
        result = await use_case_required.execute(request)

        # Verify: saved value is False, but effective is True
        assert result.setting.attachments.client_image_resize_enabled is False
        assert result.client_image_resize_effective is True

        # 2. Re-read using USER_CONFIGURABLE policy
        from filomesa.usecase.user_setting_get import GetUserSettingUseCase, GetUserSettingUseCaseRequest

        use_case_get = GetUserSettingUseCase(
            uow=uow,
            media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
            pending_retention_seconds=24 * 3600,
        )
        get_request = GetUserSettingUseCaseRequest(user_id=user_id)
        get_result = await use_case_get.execute(get_request)

        # Verify: saved value (False) now yields effective=False because policy is configurable
        assert get_result.setting.attachments.client_image_resize_enabled is False
        assert get_result.client_image_resize_effective is False
