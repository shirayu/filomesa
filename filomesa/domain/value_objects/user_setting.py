"""User setting value object."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import (
    ModelAnnotationKey,
    ModelLabelGroupId,
    ModelLabelId,
    UserId,
)
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelGroupDefinition,
    ModelSetting,
)
from filomesa.domain.value_objects.user_settings_groups import (
    AttachmentsSettingsGroup,
    ChatSettingsGroup,
    DisplaySettingsGroup,
    MediaCleanupSettingsGroup,
    ModelRuntimeSettingsGroup,
    NotificationsSettingsGroup,
)


class UserSetting(BaseModel):
    """User setting aggregate: portable settings groups plus Model Library metadata.

    Model Library metadata (`model_preferences`, `model_label_definitions`,
    `model_label_group_definitions`) is owned by the separate
    `PUT /users/me/models/metadata` contract for partial-update, delete, and
    merge semantics, but its full projection is included in the portable
    export/import document (`UserSettingExportResponse`) so that it survives
    backups and environment migrations.
    """

    model_config = ConfigDict(frozen=True, use_enum_values=True)

    user_id: UserId
    display: DisplaySettingsGroup = Field(default_factory=DisplaySettingsGroup)
    chat: ChatSettingsGroup = Field(default_factory=ChatSettingsGroup)
    attachments: AttachmentsSettingsGroup = Field(default_factory=AttachmentsSettingsGroup)
    notifications: NotificationsSettingsGroup = Field(default_factory=NotificationsSettingsGroup)
    media_cleanup: MediaCleanupSettingsGroup = Field(default_factory=MediaCleanupSettingsGroup)
    model_runtime: ModelRuntimeSettingsGroup = Field(default_factory=ModelRuntimeSettingsGroup)
    model_preferences: dict[ModelAnnotationKey, ModelSetting] | None = None
    model_label_definitions: dict[ModelLabelId, ModelLabelDefinition] | None = None
    model_label_group_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinition] | None = None
