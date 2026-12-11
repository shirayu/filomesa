"""User setting response schemas."""

from pydantic import BaseModel, Field

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    ModelAnnotationKey,
    ModelLabelGroupId,
    ModelLabelId,
)
from filomesa.domain.value_objects.media_cleanup_policy import (
    DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
    MediaCleanupMode,
    MediaCleanupPolicy,
    SystemMediaCleanupPolicy,
)
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelGroupDefinition,
    ModelSetting,
)
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy
from filomesa.domain.value_objects.user_settings_groups import (
    AttachmentsSettingsGroup,
    ChatSettingsGroup,
    DisplaySettingsGroup,
    MediaCleanupSettingsGroup,
    ModelRuntimeSettingsGroup,
    NotificationsSettingsGroup,
)


class UserSettingsResponseGroups(BaseModel):
    """The editable settings projection shared by the full-snapshot response and the export document."""

    display: DisplaySettingsGroup = Field(default_factory=DisplaySettingsGroup)
    chat: ChatSettingsGroup = Field(default_factory=ChatSettingsGroup)
    attachments: AttachmentsSettingsGroup = Field(default_factory=AttachmentsSettingsGroup)
    notifications: NotificationsSettingsGroup = Field(default_factory=NotificationsSettingsGroup)
    media_cleanup: MediaCleanupSettingsGroup = Field(default_factory=MediaCleanupSettingsGroup)
    model_runtime: ModelRuntimeSettingsGroup = Field(default_factory=ModelRuntimeSettingsGroup)


class UserSettingResponse(BaseModel):
    """Response schema for user settings."""

    settings: UserSettingsResponseGroups = Field(default_factory=UserSettingsResponseGroups)
    model_preferences: dict[ModelAnnotationKey, ModelSetting] | None = None
    model_label_definitions: dict[ModelLabelId, ModelLabelDefinition] | None = None
    model_label_group_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinition] | None = None
    media_cleanup_policy_admin: SystemMediaCleanupPolicy = Field(
        default_factory=lambda: DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY
    )
    media_cleanup_policy_effective: MediaCleanupPolicy = Field(
        default_factory=lambda: MediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    media_cleanup_policy_allowed_modes: tuple[MediaCleanupMode, ...] = (
        MediaCleanupMode.INHERIT,
        MediaCleanupMode.NEVER,
        MediaCleanupMode.IMMEDIATE,
    )
    client_image_resize_policy: ClientImageResizePolicy = ClientImageResizePolicy.USER_CONFIGURABLE
    client_image_resize_effective: bool = True
    client_image_resize_max_side_px: int = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
    client_image_resize_max_bytes: ByteSize = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
    client_image_resize_avif_quality_ratio: float = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO
    message_text_max_bytes: ByteSize = MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES
    temporary_attachment_retention_hours: int = Field(
        ge=1,
        description="Temporary chat attachment retention display duration in whole hours.",
    )
