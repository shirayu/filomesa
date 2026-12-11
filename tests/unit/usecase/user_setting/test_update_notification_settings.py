"""Tests for notification_settings updates in UpdateUserSettingUseCase."""

import uuid

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.notification_settings import NotificationSettings, NotificationSettingsUpdate
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_settings_groups import NotificationsSettingsGroup
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase, UpdateUserSettingUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestUpdateNotificationSettings:
    """Test cases for notification_settings updates."""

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

    @pytest.mark.asyncio
    async def test_update_notification_settings_merges_partial_update(
        self,
        use_case: UpdateUserSettingUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        """Partial notification_settings updates merge onto existing values, leaving others unchanged."""
        uow._user_setting_query._settings[user_id] = UserSetting(
            user_id=user_id,
            notifications=NotificationsSettingsGroup(
                notification_settings=NotificationSettings(
                    show_success_toasts=False,
                    record_success_history=True,
                    history_max_items=100,
                ),
            ),
        )

        result = await use_case.execute(
            UpdateUserSettingUseCaseRequest(
                user_id=user_id,
                notification_settings=NotificationSettingsUpdate(show_info_toasts=False, record_info_history=True),
            )
        )

        settings = result.setting.notifications.notification_settings
        assert settings.show_info_toasts is False
        assert settings.show_success_toasts is False
        assert settings.record_success_history is True
        assert settings.record_info_history is True
        assert settings.history_max_items == 100

    @pytest.mark.asyncio
    async def test_update_notification_settings_rejects_explicit_null(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id, notification_settings=None))

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_update_notification_settings_defaults_when_not_set(
        self,
        use_case: UpdateUserSettingUseCase,
        user_id: uuid.UUID,
    ) -> None:
        result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=user_id, default_model="gpt-4o"))

        assert result.setting.notifications.notification_settings == NotificationSettings()
