"""Tests for model setting (favorite/alias/notes/label) updates in UpdateUserSettingUseCase."""

import uuid

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.model_setting import ModelSetting, ModelSettingUpdate
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import Timezone
from filomesa.domain.value_objects.user_settings_groups import (
    ChatSettingsGroup,
    DisplaySettingsGroup,
    ModelRuntimeSettingsGroup,
)
from filomesa.usecase.user_setting_update import (
    UpdateUserSettingUseCase,
    UpdateUserSettingUseCaseRequest,
    UpdateUserSettingUseCaseResponse,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestUpdateModelSettings:
    """Test cases for model_preferences and delete_model_preference_keys updates."""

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
    async def test_update_model_settings_success(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """Test successful model settings update."""
        # Setup - add existing setting to stub repository
        uow._user_setting_query._settings[user_id] = sample_setting

        model_prefs_input: dict[str, ModelSettingUpdate] = {
            "mk1:gpt-4:aaaaaaaa": ModelSettingUpdate(
                alias="GPT Four",
                notes="Best model",
                label_ids=["ml_quality1"],
                favorite=True,
            ),
            "mk1:gpt-3.5:bbbbbbbb": ModelSettingUpdate(notes="Fast", label_ids=[]),
        }

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, model_preferences=model_prefs_input)

        # Execute
        result: UpdateUserSettingUseCaseResponse = await use_case.execute(request)

        # Verify
        assert isinstance(result, UpdateUserSettingUseCaseResponse)
        setting: UserSetting = result.setting
        assert setting.model_preferences is not None
        result_prefs: dict[str, ModelSetting] = setting.model_preferences
        assert "mk1:gpt-4:aaaaaaaa" in result_prefs
        assert result_prefs["mk1:gpt-4:aaaaaaaa"].alias == "GPT Four"
        assert result_prefs["mk1:gpt-4:aaaaaaaa"].notes == "Best model"
        assert result_prefs["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_quality1"]
        assert result_prefs["mk1:gpt-4:aaaaaaaa"].favorite is True
        assert result_prefs["mk1:gpt-3.5:bbbbbbbb"].notes == "Fast"

        # Verify commit was called
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_update_model_settings_empty_memo(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """Test model settings update with empty notes."""
        # Setup - add existing setting to stub repository
        uow._user_setting_query._settings[user_id] = sample_setting

        model_prefs_input: dict[str, ModelSettingUpdate] = {
            "mk1:gpt-4:aaaaaaaa": ModelSettingUpdate(notes="", label_ids=["ml_quality1"])
        }

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, model_preferences=model_prefs_input)

        # Execute
        result: UpdateUserSettingUseCaseResponse = await use_case.execute(request)

        # Verify
        setting: UserSetting = result.setting
        assert setting.model_preferences is not None
        result_prefs: dict[str, ModelSetting] = setting.model_preferences
        assert result_prefs["mk1:gpt-4:aaaaaaaa"].notes == ""
        assert result_prefs["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_quality1"]
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_update_model_settings_none(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """Test model settings update with None value (no change)."""
        # Setup - add existing setting to stub repository
        uow._user_setting_query._settings[user_id] = sample_setting

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, model_preferences=None)

        # Execute
        result: UpdateUserSettingUseCaseResponse = await use_case.execute(request)

        # Verify - model_preferences should not be updated
        setting: UserSetting = result.setting
        assert setting.model_preferences is None
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_update_model_settings_create_new_setting(
        self, use_case: UpdateUserSettingUseCase, uow: StubUnitOfWork, user_id: uuid.UUID
    ) -> None:
        """Test model settings update when no existing setting."""
        # Setup - no existing setting in repository
        model_prefs = {"mk1:gpt-4:aaaaaaaa": ModelSettingUpdate(notes="New notes", favorite=True)}

        request = UpdateUserSettingUseCaseRequest(user_id=user_id, model_preferences=model_prefs)

        # Execute
        result: UpdateUserSettingUseCaseResponse = await use_case.execute(request)

        # Verify
        setting: UserSetting = result.setting
        assert setting.model_preferences is not None
        model_prefs_result: dict[str, ModelSetting] = setting.model_preferences
        assert model_prefs_result["mk1:gpt-4:aaaaaaaa"].notes == "New notes"
        assert model_prefs_result["mk1:gpt-4:aaaaaaaa"].favorite is True
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_update_multiple_settings_with_model_settings(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """Test updating multiple setting fields including model settings."""
        # Setup - add existing setting to stub repository
        uow._user_setting_query._settings[user_id] = sample_setting

        model_prefs = {"mk1:gpt-4:aaaaaaaa": ModelSettingUpdate(notes="Updated")}

        request = UpdateUserSettingUseCaseRequest(
            user_id=user_id, timezone=Timezone.UTC, default_model="gpt-3.5", model_preferences=model_prefs
        )

        # Execute
        result: UpdateUserSettingUseCaseResponse = await use_case.execute(request)

        # Verify all fields
        setting: UserSetting = result.setting
        assert setting.display.timezone == "UTC"
        assert setting.model_runtime.default_model == "primary/gpt-3.5"
        assert setting.model_preferences is not None
        model_prefs_result: dict[str, ModelSetting] = setting.model_preferences
        assert model_prefs_result["mk1:gpt-4:aaaaaaaa"].notes == "Updated"
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_update_model_settings_rejects_null_fields(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_setting: UserSetting,
    ) -> None:
        """Explicit null label commands raise validation errors."""
        # Setup - add existing setting to stub repository
        uow._user_setting_query._settings[user_id] = sample_setting

        request = UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            delete_model_label_ids=None,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception: AppException = exc_info.value
        assert exception.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_delete_model_preference_keys_removes_selected_keys(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            model_preferences={
                "mk1:gpt-4:aaaaaaaa": ModelSetting(notes="delete"),
                "mk1:gpt-4:bbbbbbbb": ModelSetting(notes="keep"),
            },
        )

        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                delete_model_preference_keys=["mk1:gpt-4:aaaaaaaa"],
            )
        )

        assert result.setting.model_preferences is not None
        assert set(result.setting.model_preferences) == {"mk1:gpt-4:bbbbbbbb"}

    @pytest.mark.asyncio
    async def test_delete_model_preference_keys_rejects_explicit_null(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id, delete_model_preference_keys=None))

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_delete_model_preference_keys_keeps_none_settings_as_none(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        uow._user_setting_query._settings[user_id] = UserSetting(user_id=user_id, model_preferences=None)

        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                delete_model_preference_keys=["mk1:gpt-4:aaaaaaaa"],
            )
        )

        assert result.setting.model_preferences is None
