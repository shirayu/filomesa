"""Export envelope endpoint tests for GET /users/me/settings/export."""

from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.presentation.api.user_setting import export_user_settings
from filomesa.presentation.schemas.responses.user_setting_export import (
    USER_SETTING_EXPORT_SCHEMA_VERSION,
    UserSettingExportResponse,
)
from filomesa.usecase.user_setting_get import GetUserSettingUseCaseResponse


def _anonymous_user() -> User:
    return User(id=None, username="guest", email="guest@example.com", role=UserRole.USER, is_active=True)


class TestUserSettingExportResponseSchema:
    def test_schema_version_is_required_and_limited_to_current_version(self) -> None:
        schema = UserSettingExportResponse.model_json_schema()

        assert "schema_version" in schema["required"]
        assert schema["$defs"]["UserSettingExportSchemaVersion"]["enum"] == [USER_SETTING_EXPORT_SCHEMA_VERSION]


class TestExportUserSettingsEndpoint:
    """Tests for export_user_settings endpoint."""

    @pytest.mark.asyncio
    async def test_export_user_settings_requires_user_id(self, mock_get_usecase: AsyncMock) -> None:
        """Ensure missing user id raises AppException."""
        with pytest.raises(AppException) as exc_info:
            await export_user_settings(_anonymous_user(), mock_get_usecase)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        mock_get_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_export_user_settings_returns_editable_fields_only(
        self, sample_user: User, sample_setting: UserSetting, mock_get_usecase: AsyncMock
    ) -> None:
        """Verify the export envelope mirrors editable fields and carries a schema version."""
        mock_get_usecase.execute.return_value = GetUserSettingUseCaseResponse(
            setting=sample_setting,
            client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE,
            client_image_resize_effective=True,
            client_image_resize_max_side_px=2048,
            client_image_resize_max_bytes=2_097_152,
            client_image_resize_avif_quality_ratio=0.85,
            message_text_max_bytes=307_200,
            temporary_attachment_retention_hours=2,
        )

        response = await export_user_settings(sample_user, mock_get_usecase)

        assert isinstance(response, UserSettingExportResponse)
        assert response.schema_version == USER_SETTING_EXPORT_SCHEMA_VERSION
        assert response.settings.display.timezone == sample_setting.display.timezone
        assert (
            response.settings.chat.title_generation.auto_title_generation_enabled
            == sample_setting.chat.title_generation.auto_title_generation_enabled
        )
        assert response.settings.chat.export.chat_export_scope == sample_setting.chat.export.chat_export_scope
        assert (
            response.settings.notifications.notification_settings == sample_setting.notifications.notification_settings
        )
        assert response.settings.media_cleanup.media_cleanup_policy == sample_setting.media_cleanup.media_cleanup_policy

    @pytest.mark.asyncio
    async def test_export_user_settings_excludes_system_derived_fields(
        self, sample_user: User, sample_setting: UserSetting, mock_get_usecase: AsyncMock
    ) -> None:
        """Verify the envelope has no system-derived read-only fields."""
        mock_get_usecase.execute.return_value = GetUserSettingUseCaseResponse(
            setting=sample_setting,
            client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE,
            client_image_resize_effective=True,
            client_image_resize_max_side_px=2048,
            client_image_resize_max_bytes=2_097_152,
            client_image_resize_avif_quality_ratio=0.85,
            message_text_max_bytes=307_200,
            temporary_attachment_retention_hours=2,
        )

        response = await export_user_settings(sample_user, mock_get_usecase)

        dumped = response.model_dump()
        excluded_fields = {
            "user_id",
            "media_cleanup_policy_admin",
            "media_cleanup_policy_effective",
            "media_cleanup_policy_allowed_modes",
            "client_image_resize_policy",
            "client_image_resize_effective",
            "client_image_resize_max_side_px",
            "client_image_resize_max_bytes",
            "client_image_resize_avif_quality_ratio",
            "message_text_max_bytes",
            "temporary_attachment_retention_hours",
        }
        assert excluded_fields.isdisjoint(dumped.keys())
        assert excluded_fields.isdisjoint(UserSettingExportResponse.model_fields.keys())

    @pytest.mark.asyncio
    async def test_export_user_settings_includes_model_library_metadata(
        self, sample_user: User, sample_setting: UserSetting, mock_get_usecase: AsyncMock
    ) -> None:
        """Verify the envelope carries Model Library labels, groups, and per-model settings."""
        mock_get_usecase.execute.return_value = GetUserSettingUseCaseResponse(
            setting=sample_setting,
            client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE,
            client_image_resize_effective=True,
            client_image_resize_max_side_px=2048,
            client_image_resize_max_bytes=2_097_152,
            client_image_resize_avif_quality_ratio=0.85,
            message_text_max_bytes=307_200,
            temporary_attachment_retention_hours=2,
        )

        response = await export_user_settings(sample_user, mock_get_usecase)

        assert response.settings.model_preferences == sample_setting.model_preferences
        assert response.settings.model_label_definitions == sample_setting.model_label_definitions
        assert response.settings.model_label_group_definitions == sample_setting.model_label_group_definitions
        assert sample_setting.model_preferences is not None
        assert sample_setting.model_label_definitions is not None
        assert sample_setting.model_label_group_definitions is not None
