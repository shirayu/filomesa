"""User setting API endpoint tests."""

from typing import Any, Protocol, runtime_checkable
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_model_view import ChatModelGroupingMode
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, UserMediaCleanupPolicy
from filomesa.domain.value_objects.model_setting import ModelSettingUpdate
from filomesa.domain.value_objects.notification_settings import NotificationSettings, NotificationSettingsUpdate
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import ChatExportScope, SessionOpenScrollPosition, Timezone
from filomesa.domain.value_objects.user_settings_groups import NotificationsSettingsGroup
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.api.chat_models import update_model_user_metadata
from filomesa.presentation.api.user_setting import (
    get_user_settings,
    update_attachments_settings,
    update_chat_settings,
    update_display_settings,
    update_media_cleanup_settings,
    update_model_runtime_settings,
    update_notifications_settings,
)
from filomesa.presentation.api.user_setting import router as user_setting_router
from filomesa.presentation.schemas.requests.user_setting import (
    UpdateAttachmentsSettingRequest,
    UpdateChatSettingRequest,
    UpdateDisplaySettingRequest,
    UpdateMediaCleanupSettingRequest,
    UpdateModelRuntimeSettingRequest,
    UpdateModelUserMetadataRequest,
    UpdateNotificationsSettingRequest,
)
from filomesa.presentation.schemas.responses.user_setting import UserSettingResponse
from filomesa.usecase.user_setting_get import GetUserSettingUseCaseResponse
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCaseResponse


@runtime_checkable
class _RouterWithRoutes(Protocol):
    routes: list[object]


def _route_methods(router: object, path: str) -> set[str]:
    methods = set[str]()
    router_with_routes = router if isinstance(router, _RouterWithRoutes) else None
    if router_with_routes is None:
        raise TypeError("expected a router with routes")
    for route in router_with_routes.routes:
        if getattr(route, "path", None) == path:
            methods.update(getattr(route, "methods", set()))
    return methods


def _anonymous_user() -> User:
    return User(id=None, username="guest", email="guest@example.com", role=UserRole.USER, is_active=True)


def _setting_update_response(setting: UserSetting) -> UpdateUserSettingUseCaseResponse:
    return UpdateUserSettingUseCaseResponse(
        setting=setting,
        client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE,
        client_image_resize_effective=True,
        client_image_resize_max_side_px=2048,
        client_image_resize_max_bytes=2_097_152,
        client_image_resize_avif_quality_ratio=0.85,
        message_text_max_bytes=307_200,
        temporary_attachment_retention_hours=2,
    )


class TestGetUserSettingsEndpoint:
    """Tests for get_user_settings endpoint."""

    @pytest.mark.asyncio
    async def test_get_user_settings_requires_user_id(self, mock_get_usecase: AsyncMock) -> None:
        """Ensure missing user id raises AppException."""
        with pytest.raises(AppException) as exc_info:
            await get_user_settings(_anonymous_user(), mock_get_usecase)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        mock_get_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_user_settings_returns_response(
        self, sample_user: User, sample_setting: UserSetting, mock_get_usecase: AsyncMock
    ) -> None:
        """Verify successful response mirrors use case setting fields."""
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

        response = await get_user_settings(sample_user, mock_get_usecase)

        assert isinstance(response, UserSettingResponse)
        assert response.settings.display.timezone == sample_setting.display.timezone
        assert (
            response.settings.chat.title_generation.auto_title_generation_enabled
            == sample_setting.chat.title_generation.auto_title_generation_enabled
        )
        assert response.settings.chat.session_display.session_open_scroll_position == SessionOpenScrollPosition.BOTTOM
        assert response.settings.chat.session_display.show_session_message_count is True
        assert response.settings.chat.session_display.show_session_preview is False
        assert response.model_preferences == sample_setting.model_preferences
        assert response.model_label_definitions == sample_setting.model_label_definitions
        assert response.client_image_resize_max_side_px == 2048
        assert response.client_image_resize_max_bytes == 2_097_152
        assert response.client_image_resize_avif_quality_ratio == 0.85
        assert response.temporary_attachment_retention_hours == 2
        assert response.settings.chat.chat_model_view.grouping_mode == ChatModelGroupingMode.NONE
        assert (
            response.settings.chat.chat_parameter_view.pinned_parameters
            == sample_setting.chat.chat_parameter_view.pinned_parameters
        )
        assert response.settings.chat.export.chat_export_scope == ChatExportScope.ACTIVE_PATH
        assert response.settings.chat.composer_text_draft_persistence_enabled is False
        mock_get_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_settings_returns_saved_notification_settings(
        self, sample_user: User, sample_setting: UserSetting, mock_get_usecase: AsyncMock
    ) -> None:
        """Verify the full snapshot preserves saved notification settings."""
        notification_settings = NotificationSettings(
            show_success_toasts=False,
            show_info_toasts=False,
            record_success_history=True,
            record_info_history=True,
            workflow_notifications_enabled=False,
            save_error_context=False,
            history_max_items=17,
        )
        setting = sample_setting.model_copy(
            update={"notifications": NotificationsSettingsGroup(notification_settings=notification_settings)}
        )
        mock_get_usecase.execute.return_value = GetUserSettingUseCaseResponse(
            setting=setting,
            client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE,
            client_image_resize_effective=True,
            client_image_resize_max_side_px=2048,
            client_image_resize_max_bytes=2_097_152,
            client_image_resize_avif_quality_ratio=0.85,
            message_text_max_bytes=307_200,
            temporary_attachment_retention_hours=2,
        )

        response = await get_user_settings(sample_user, mock_get_usecase)

        assert response.settings.notifications.notification_settings == notification_settings


class TestUpdateUserSettingsEndpoint:
    """Tests for region-scoped setting update endpoints."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("endpoint", "update_request"),
        [
            (update_display_settings, UpdateDisplaySettingRequest(timezone=Timezone.UTC)),
            (update_chat_settings, UpdateChatSettingRequest(composer_text_draft_persistence_enabled=False)),
            (update_attachments_settings, UpdateAttachmentsSettingRequest(client_image_resize_enabled=False)),
            (update_notifications_settings, UpdateNotificationsSettingRequest(notification_settings=None)),
            (update_model_runtime_settings, UpdateModelRuntimeSettingRequest(default_model="mixtral")),
            (
                update_media_cleanup_settings,
                UpdateMediaCleanupSettingRequest(
                    media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
                ),
            ),
        ],
    )
    async def test_region_update_settings_require_user_id(
        self,
        endpoint: Any,
        update_request: Any,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Ensure every region-scoped update endpoint rejects users without an id."""
        with pytest.raises(AppException) as exc_info:
            await endpoint(update_request, _anonymous_user(), mock_update_usecase)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        mock_update_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_display_settings_only_passes_set_fields(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Ensure only display fields explicitly set are forwarded to the use case."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)
        update_request = UpdateDisplaySettingRequest(
            timezone=Timezone.LOCALTIME,
        )

        response = await update_display_settings(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert call_request.user_id == sample_user.id
        assert call_request.is_field_set("timezone")
        assert "default_model" not in call_request.__class__.model_fields
        assert isinstance(response, UserSettingResponse)

    @pytest.mark.asyncio
    async def test_update_chat_settings_forwards_session_display_fields(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Ensure the whole session display submodel reaches the chat update use case, including false values."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)
        update_request = UpdateChatSettingRequest(
            session_display=sample_setting.chat.session_display.model_copy(
                update={"show_session_message_count": True, "show_session_preview": False}
            ),
        )

        response = await update_chat_settings(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert call_request.user_id == sample_user.id
        assert call_request.is_field_set("session_display")
        assert call_request.session_display.show_session_message_count is True
        assert call_request.session_display.show_session_preview is False
        assert isinstance(response, UserSettingResponse)

    @pytest.mark.asyncio
    async def test_update_chat_settings_forwards_auto_save_workflow_execution_history_flag(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Ensure the auto-save workflow execution history flag reaches the chat update use case."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)
        update_request = UpdateChatSettingRequest(auto_save_workflow_execution_history_enabled=True)

        response = await update_chat_settings(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert call_request.user_id == sample_user.id
        assert call_request.is_field_set("auto_save_workflow_execution_history_enabled")
        assert call_request.auto_save_workflow_execution_history_enabled is True
        assert isinstance(response, UserSettingResponse)

    @pytest.mark.asyncio
    async def test_get_user_settings_defaults_auto_save_workflow_execution_history_to_false(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_get_usecase: AsyncMock,
    ) -> None:
        """Ensure the default-OFF auto-save flag surfaces in the full-snapshot response."""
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

        response = await get_user_settings(sample_user, mock_get_usecase)

        assert response.settings.chat.auto_save_workflow_execution_history_enabled is False

    @pytest.mark.asyncio
    async def test_update_notifications_settings_returns_saved_notification_settings(
        self, sample_user: User, sample_setting: UserSetting, mock_update_usecase: AsyncMock
    ) -> None:
        """Verify notification updates return the persisted full snapshot."""
        notification_settings = NotificationSettings(
            show_success_toasts=False,
            show_info_toasts=False,
            record_success_history=True,
            record_info_history=True,
            workflow_notifications_enabled=False,
            save_error_context=False,
            history_max_items=17,
        )
        setting = sample_setting.model_copy(
            update={"notifications": NotificationsSettingsGroup(notification_settings=notification_settings)}
        )
        mock_update_usecase.execute.return_value = _setting_update_response(setting)

        response = await update_notifications_settings(
            UpdateNotificationsSettingRequest(
                notification_settings=NotificationSettingsUpdate(show_success_toasts=False),
            ),
            sample_user,
            mock_update_usecase,
        )

        assert response.settings.notifications.notification_settings == notification_settings

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("endpoint", "update_request", "field_name"),
        [
            (
                update_chat_settings,
                UpdateChatSettingRequest(composer_text_draft_persistence_enabled=False),
                "composer_text_draft_persistence_enabled",
            ),
            (
                update_attachments_settings,
                UpdateAttachmentsSettingRequest(client_image_resize_enabled=False),
                "client_image_resize_enabled",
            ),
            (
                update_notifications_settings,
                UpdateNotificationsSettingRequest(notification_settings=None),
                "notification_settings",
            ),
            (
                update_model_runtime_settings,
                UpdateModelRuntimeSettingRequest(default_model="mixtral"),
                "default_model",
            ),
            (
                update_media_cleanup_settings,
                UpdateMediaCleanupSettingRequest(
                    media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
                ),
                "media_cleanup_policy",
            ),
        ],
    )
    async def test_region_update_settings_only_pass_set_fields(
        self,
        endpoint: Any,
        update_request: Any,
        field_name: str,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Ensure region-scoped update endpoints forward explicit fields."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)

        response = await endpoint(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert call_request.user_id == sample_user.id
        assert call_request.is_field_set(field_name)
        assert isinstance(response, UserSettingResponse)

    @pytest.mark.asyncio
    async def test_update_model_user_metadata_forwards_model_setting_updates(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Ensure model setting updates are forwarded by the models endpoint."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)
        model_setting = ModelSettingUpdate(notes="memo", favorite=True)
        update_request = UpdateModelUserMetadataRequest(model_preferences={"mk1:mixtral:aaaaaaaa": model_setting})

        await update_model_user_metadata(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert call_request.is_field_set("model_preferences")
        assert call_request.model_preferences is not None
        assert list(call_request.model_preferences.keys()) == ["mk1:mixtral:aaaaaaaa"]
        assert call_request.model_preferences["mk1:mixtral:aaaaaaaa"] == model_setting

    @pytest.mark.asyncio
    async def test_update_model_user_metadata_forwards_none_model_settings(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """Explicit null model_preferences is forwarded to the use case."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)
        update_request = UpdateModelUserMetadataRequest(model_preferences=None)

        await update_model_user_metadata(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert call_request.is_field_set("model_preferences")
        assert call_request.model_preferences is None

    @pytest.mark.asyncio
    async def test_update_model_user_metadata_without_model_settings_keeps_field_unset(
        self,
        sample_user: User,
        sample_setting: UserSetting,
        mock_update_usecase: AsyncMock,
    ) -> None:
        """When model_preferences is omitted, use case request should keep it unset."""
        mock_update_usecase.execute.return_value = _setting_update_response(sample_setting)
        update_request = UpdateModelUserMetadataRequest(delete_model_preference_keys=["mk1:mixtral:aaaaaaaa"])

        await update_model_user_metadata(update_request, sample_user, mock_update_usecase)

        call_request = mock_update_usecase.execute.call_args.args[0]
        assert not call_request.is_field_set("model_preferences")
        assert call_request.model_preferences is None

    @pytest.mark.asyncio
    async def test_update_model_user_metadata_requires_user_id(self, mock_update_usecase: AsyncMock) -> None:
        """Ensure the model metadata endpoint rejects users without an id."""
        update_request = UpdateModelUserMetadataRequest(delete_model_preference_keys=["mk1:mixtral:aaaaaaaa"])

        with pytest.raises(AppException) as exc_info:
            await update_model_user_metadata(update_request, _anonymous_user(), mock_update_usecase)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        mock_update_usecase.execute.assert_not_called()


class TestUserSettingRegionRoutes:
    """Contract tests for region-scoped setting API routes."""

    def test_region_update_routes_are_registered_as_put(self) -> None:
        expected_routes = {
            "/api/users/me/settings/display",
            "/api/users/me/settings/chat",
            "/api/users/me/settings/attachments",
            "/api/users/me/settings/notifications",
            "/api/users/me/settings/model/runtime",
            "/api/users/me/settings/media/cleanup",
        }

        for path in expected_routes:
            assert "PUT" in _route_methods(user_setting_router, path)

    def test_full_snapshot_read_route_remains_get_only(self) -> None:
        methods = _route_methods(user_setting_router, "/api/users/me/settings")

        assert "GET" in methods
        assert "PUT" not in methods

    def test_export_route_is_registered_as_get_only(self) -> None:
        methods = _route_methods(user_setting_router, "/api/users/me/settings/export")

        assert "GET" in methods
        assert "PUT" not in methods

    def test_model_user_metadata_route_is_owned_by_models_area(self) -> None:
        assert "PUT" in _route_methods(chat_models_router, "/api/users/me/models/metadata")
