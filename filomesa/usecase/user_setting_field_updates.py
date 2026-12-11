"""Non-nullable-submodel and model-setting field update helpers."""

from typing import Any

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ModelAnnotationKey
from filomesa.domain.value_objects.model_setting import ModelSetting, ModelSettingUpdate
from filomesa.domain.value_objects.notification_settings import NotificationSettingsUpdate
from filomesa.domain.value_objects.user_setting import UserSetting


def apply_chat_group_submodel(
    setting: UserSetting,
    field_name: str,
    value: Any | None,
) -> UserSetting:
    """Replace a whole nested submodel on the `chat` group; the field cannot be cleared to null."""
    if value is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, f"{field_name} cannot be null")
    updated_chat = setting.chat.model_copy(update={field_name: value})
    return setting.model_copy(deep=True, update={"chat": updated_chat})


def apply_model_settings(
    setting: UserSetting,
    updates: dict[ModelAnnotationKey, ModelSettingUpdate] | None,
) -> UserSetting:
    if updates is None:
        return setting.model_copy(deep=True, update={"model_preferences": None})

    existing_settings = setting.model_preferences or {}
    merged_settings: dict[ModelAnnotationKey, ModelSetting] = dict(existing_settings)

    for model_id, update in updates.items():
        current_setting = existing_settings.get(model_id)
        merged_settings[model_id] = update.to_domain(current_setting)

    return setting.model_copy(deep=True, update={"model_preferences": merged_settings})


def apply_notification_settings(
    setting: UserSetting,
    update: NotificationSettingsUpdate | None,
) -> UserSetting:
    if update is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "notification_settings cannot be null")

    updated_notifications = setting.notifications.model_copy(
        update={"notification_settings": update.to_domain(setting.notifications.notification_settings)}
    )
    return setting.model_copy(deep=True, update={"notifications": updated_notifications})


def delete_model_settings(
    setting: UserSetting,
    model_keys: list[ModelAnnotationKey] | None,
) -> UserSetting:
    if model_keys is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "delete_model_preference_keys cannot be null")

    model_key_set = set(model_keys)
    merged_settings = {
        model_key: model_setting
        for model_key, model_setting in (setting.model_preferences or {}).items()
        if model_key not in model_key_set
    }

    return setting.model_copy(
        deep=True,
        update={"model_preferences": merged_settings if setting.model_preferences is not None else None},
    )
