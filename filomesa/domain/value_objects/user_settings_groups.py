"""Responsibility-scoped User Settings group value objects.

Each group is the single source of truth for one region-scoped editable
surface. `UserSetting` composes these groups; the API response projection,
the portable export/import document, and region PUT use cases all read and
write the same group types instead of re-declaring their fields.
"""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.constants import UserSettingDefaults
from filomesa.domain.value_objects.chat_export import ChatExportSettings
from filomesa.domain.value_objects.chat_model_view import ChatModelViewSettings
from filomesa.domain.value_objects.chat_parameter_view import ChatParameterViewSettings
from filomesa.domain.value_objects.chat_session_display import ChatSessionDisplaySettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.identifiers import ByteSize
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, UserMediaCleanupPolicy
from filomesa.domain.value_objects.notification_settings import NotificationSettings
from filomesa.domain.value_objects.reasoning_effort import UserReasoningEffort
from filomesa.domain.value_objects.user_setting_enums import Timezone


class DisplaySettingsGroup(BaseModel):
    """Display region: timezone."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timezone: Timezone = Timezone.LOCALTIME


class ChatSettingsGroup(BaseModel):
    """Chat region: thin wrapper composing title generation, session display, export,
    model/parameter view, and standalone chat toggles."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title_generation: ChatTitleGenerationSettings = Field(default_factory=ChatTitleGenerationSettings)
    session_display: ChatSessionDisplaySettings = Field(default_factory=ChatSessionDisplaySettings)
    export: ChatExportSettings = Field(default_factory=ChatExportSettings)
    chat_model_view: ChatModelViewSettings = Field(default_factory=ChatModelViewSettings)
    chat_parameter_view: ChatParameterViewSettings = Field(default_factory=ChatParameterViewSettings)
    composer_text_draft_persistence_enabled: bool = True
    reasoning_effort_default: UserReasoningEffort | None = None
    auto_save_workflow_execution_history_enabled: bool = False


class AttachmentsSettingsGroup(BaseModel):
    """Attachments region: paste-to-attachment threshold, client image resize toggle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    long_text_paste_auto_attach_threshold_bytes: ByteSize | None = Field(
        default=UserSettingDefaults.DEFAULT_LONG_TEXT_PASTE_AUTO_ATTACH_THRESHOLD_BYTES,
        ge=1,
    )
    client_image_resize_enabled: bool = True


class NotificationsSettingsGroup(BaseModel):
    """Notifications region: wraps the existing NotificationSettings value object."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    notification_settings: NotificationSettings = Field(default_factory=NotificationSettings)


class MediaCleanupSettingsGroup(BaseModel):
    """Media cleanup region: the user's own cleanup policy selection."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    media_cleanup_policy: UserMediaCleanupPolicy = Field(
        default_factory=lambda: UserMediaCleanupPolicy(mode=MediaCleanupMode.INHERIT)
    )


class ModelRuntimeSettingsGroup(BaseModel):
    """Model runtime region: the user's selected default model reference."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    default_model: str | None = None


__all__ = [
    "AttachmentsSettingsGroup",
    "ChatSettingsGroup",
    "DisplaySettingsGroup",
    "MediaCleanupSettingsGroup",
    "ModelRuntimeSettingsGroup",
    "NotificationsSettingsGroup",
]
