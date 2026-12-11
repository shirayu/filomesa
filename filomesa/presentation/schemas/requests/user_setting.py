"""User setting request schemas."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.chat_export import ChatExportSettings
from filomesa.domain.value_objects.chat_model_view import ChatModelViewSettings
from filomesa.domain.value_objects.chat_parameter_view import ChatParameterViewSettings
from filomesa.domain.value_objects.chat_session_display import ChatSessionDisplaySettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    ModelAnnotationKey,
    ModelLabelGroupId,
    ModelLabelId,
)
from filomesa.domain.value_objects.media_cleanup_policy import UserMediaCleanupPolicy
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinitionUpdate,
    ModelLabelGroupDefinitionUpdate,
    ModelLabelMerge,
    ModelSettingUpdate,
)
from filomesa.domain.value_objects.notification_settings import NotificationSettingsUpdate
from filomesa.domain.value_objects.reasoning_effort import UserReasoningEffort
from filomesa.domain.value_objects.user_setting_enums import Timezone


class UpdateUserSettingRequest(BaseModel):
    """Request schema for updating user settings."""

    timezone: Timezone | None = None
    title_generation: ChatTitleGenerationSettings | None = None
    session_display: ChatSessionDisplaySettings | None = None
    export: ChatExportSettings | None = None
    composer_text_draft_persistence_enabled: bool | None = None
    client_image_resize_enabled: bool | None = None
    long_text_paste_auto_attach_threshold_bytes: ByteSize | None = Field(
        default=None,
        ge=1,
        description="UTF-8 byte threshold for converting pasted text into a text attachment; null disables it.",
    )
    default_model: str | None = None
    reasoning_effort_default: UserReasoningEffort | None = None
    chat_model_view: ChatModelViewSettings | None = None
    chat_parameter_view: ChatParameterViewSettings | None = None
    auto_save_workflow_execution_history_enabled: bool | None = None
    model_preferences: dict[ModelAnnotationKey, ModelSettingUpdate] | None = None
    delete_model_preference_keys: list[ModelAnnotationKey] | None = None
    model_label_definitions: dict[ModelLabelId, ModelLabelDefinitionUpdate] | None = None
    model_label_group_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinitionUpdate] | None = None
    delete_model_label_ids: list[ModelLabelId] | None = None
    delete_model_label_group_ids: list[ModelLabelGroupId] | None = None
    merge_model_labels: list[ModelLabelMerge] | None = None
    notification_settings: NotificationSettingsUpdate | None = None

    def is_field_set(self, field_name: str) -> bool:
        """Check if a field was explicitly set in the request."""
        return field_name in self.model_fields_set

    def get_set_fields(self) -> dict[str, Any]:
        """Get dictionary of only the fields that were explicitly set."""
        return {field: getattr(self, field) for field in self.model_fields_set}


class _ClosedSettingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def get_set_fields(self) -> dict[str, Any]:
        """Get dictionary of only the fields that were explicitly set."""
        return {field: getattr(self, field) for field in self.model_fields_set}


class UpdateDisplaySettingRequest(_ClosedSettingRequest):
    """Request schema for updating display settings."""

    timezone: Timezone | None = None


class UpdateChatSettingRequest(_ClosedSettingRequest):
    """Request schema for updating chat settings."""

    title_generation: ChatTitleGenerationSettings | None = None
    session_display: ChatSessionDisplaySettings | None = None
    export: ChatExportSettings | None = None
    composer_text_draft_persistence_enabled: bool | None = None
    reasoning_effort_default: UserReasoningEffort | None = None
    chat_model_view: ChatModelViewSettings | None = None
    chat_parameter_view: ChatParameterViewSettings | None = None
    auto_save_workflow_execution_history_enabled: bool | None = None


class UpdateAttachmentsSettingRequest(_ClosedSettingRequest):
    """Request schema for updating attachment settings."""

    long_text_paste_auto_attach_threshold_bytes: ByteSize | None = Field(default=None, ge=1)
    client_image_resize_enabled: bool | None = None


class UpdateMediaCleanupSettingRequest(_ClosedSettingRequest):
    """Request schema for updating the user's media cleanup setting."""

    media_cleanup_policy: UserMediaCleanupPolicy


class UpdateNotificationsSettingRequest(_ClosedSettingRequest):
    """Request schema for updating notification settings."""

    notification_settings: NotificationSettingsUpdate | None = None


class UpdateModelRuntimeSettingRequest(_ClosedSettingRequest):
    """Request schema for updating model runtime settings."""

    default_model: str | None = None


class UpdateModelUserMetadataRequest(_ClosedSettingRequest):
    """Request schema for updating user-owned model metadata."""

    model_preferences: dict[ModelAnnotationKey, ModelSettingUpdate] | None = None
    delete_model_preference_keys: list[ModelAnnotationKey] | None = None
    model_label_definitions: dict[ModelLabelId, ModelLabelDefinitionUpdate] | None = None
    model_label_group_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinitionUpdate] | None = None
    delete_model_label_ids: list[ModelLabelId] | None = None
    delete_model_label_group_ids: list[ModelLabelGroupId] | None = None
    merge_model_labels: list[ModelLabelMerge] | None = None
