"""User setting export envelope schema."""

from enum import IntEnum
from typing import Final

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import ModelAnnotationKey, ModelLabelGroupId, ModelLabelId
from filomesa.domain.value_objects.model_setting import ModelLabelDefinition, ModelLabelGroupDefinition, ModelSetting
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_settings_groups import (
    AttachmentsSettingsGroup,
    ChatSettingsGroup,
    DisplaySettingsGroup,
    MediaCleanupSettingsGroup,
    ModelRuntimeSettingsGroup,
    NotificationsSettingsGroup,
)


class UserSettingExportSchemaVersion(IntEnum):
    V3 = 3


USER_SETTING_EXPORT_SCHEMA_VERSION: Final[int] = UserSettingExportSchemaVersion.V3.value


class UserSettingExportSettings(BaseModel):
    """The portable group projection shared by the export document and the API response."""

    model_config = ConfigDict(extra="forbid")

    display: DisplaySettingsGroup
    chat: ChatSettingsGroup
    attachments: AttachmentsSettingsGroup
    notifications: NotificationsSettingsGroup
    media_cleanup: MediaCleanupSettingsGroup
    model_runtime: ModelRuntimeSettingsGroup
    model_preferences: dict[ModelAnnotationKey, ModelSetting] | None = None
    model_label_definitions: dict[ModelLabelId, ModelLabelDefinition] | None = None
    model_label_group_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinition] | None = None


class UserSettingExportResponse(BaseModel):
    """Portable snapshot of a user's editable settings for download and later restore.

    Contains the portable settings groups and Model Library user metadata
    (model_preferences, model_label_definitions, model_label_group_definitions),
    so that these are preserved across environment migrations and backups.
    System-derived read-only fields (for example effective media cleanup policy
    or attachment limits) remain excluded. The ``PUT /users/me/models/metadata``
    contract remains the sole owner of Model Library partial-update, delete, and
    merge semantics; this envelope only carries the full projection for backup
    and restore. Only ``schema_version: 3`` is accepted; there is no v1/v2
    compatibility path.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: UserSettingExportSchemaVersion
    settings: UserSettingExportSettings


def user_setting_export_response_from_setting(setting: UserSetting) -> UserSettingExportResponse:
    """Map the portable settings groups and Model Library metadata of a UserSetting into the export envelope.

    The account-specific user_id is excluded by omission.
    """
    return UserSettingExportResponse(
        schema_version=UserSettingExportSchemaVersion.V3,
        settings=UserSettingExportSettings(
            display=setting.display,
            chat=setting.chat,
            attachments=setting.attachments,
            notifications=setting.notifications,
            media_cleanup=setting.media_cleanup,
            model_runtime=setting.model_runtime,
            model_preferences=setting.model_preferences,
            model_label_definitions=setting.model_label_definitions,
            model_label_group_definitions=setting.model_label_group_definitions,
        ),
    )
