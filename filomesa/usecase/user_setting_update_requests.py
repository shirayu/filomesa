"""Request contracts for user setting update regions."""

from pydantic import Field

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
    UserId,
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
from filomesa.usecase.common.types import UseCaseRequest


class UpdateUserSettingUseCaseRequestBase(UseCaseRequest):
    """Base request for user setting update regions."""

    user_id: UserId


class UpdateUserSettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update user setting request."""

    timezone: Timezone | None = None
    title_generation: ChatTitleGenerationSettings | None = None
    session_display: ChatSessionDisplaySettings | None = None
    export: ChatExportSettings | None = None
    composer_text_draft_persistence_enabled: bool | None = None
    client_image_resize_enabled: bool | None = None
    long_text_paste_auto_attach_threshold_bytes: ByteSize | None = Field(default=None, ge=1)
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
    media_cleanup_policy: UserMediaCleanupPolicy | None = None


class UpdateDisplaySettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update display setting request."""

    timezone: Timezone | None = None


class UpdateChatSettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update chat setting request."""

    title_generation: ChatTitleGenerationSettings | None = None
    session_display: ChatSessionDisplaySettings | None = None
    export: ChatExportSettings | None = None
    composer_text_draft_persistence_enabled: bool | None = None
    reasoning_effort_default: UserReasoningEffort | None = None
    chat_model_view: ChatModelViewSettings | None = None
    chat_parameter_view: ChatParameterViewSettings | None = None
    auto_save_workflow_execution_history_enabled: bool | None = None


class UpdateAttachmentsSettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update attachment setting request."""

    long_text_paste_auto_attach_threshold_bytes: ByteSize | None = Field(default=None, ge=1)
    client_image_resize_enabled: bool | None = None


class UpdateNotificationsSettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update notification setting request."""

    notification_settings: NotificationSettingsUpdate | None = None


class UpdateMediaCleanupSettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update media cleanup setting request."""

    media_cleanup_policy: UserMediaCleanupPolicy


class UpdateModelRuntimeSettingUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update model runtime setting request."""

    default_model: str | None = None


class UpdateModelUserMetadataUseCaseRequest(UpdateUserSettingUseCaseRequestBase):
    """Update user-owned model metadata request."""

    model_preferences: dict[ModelAnnotationKey, ModelSettingUpdate] | None = None
    delete_model_preference_keys: list[ModelAnnotationKey] | None = None
    model_label_definitions: dict[ModelLabelId, ModelLabelDefinitionUpdate] | None = None
    model_label_group_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinitionUpdate] | None = None
    delete_model_label_ids: list[ModelLabelId] | None = None
    delete_model_label_group_ids: list[ModelLabelGroupId] | None = None
    merge_model_labels: list[ModelLabelMerge] | None = None
