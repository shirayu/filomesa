"""Model label setting update helpers."""

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ModelAnnotationKey, ModelLabelGroupId, ModelLabelId
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelDefinitionUpdate,
    ModelLabelGroupDefinition,
    ModelLabelGroupDefinitionUpdate,
    ModelLabelMerge,
    ModelSetting,
)
from filomesa.domain.value_objects.user_setting import UserSetting


def apply_model_label_definitions(
    setting: UserSetting,
    updates: dict[ModelLabelId, ModelLabelDefinitionUpdate] | None,
) -> UserSetting:
    if updates is None:
        return setting.model_copy(deep=True, update={"model_label_definitions": None})

    existing_definitions = setting.model_label_definitions or {}
    merged_definitions: dict[ModelLabelId, ModelLabelDefinition] = dict(existing_definitions)

    for label_id, update in updates.items():
        current_definition = existing_definitions.get(label_id)
        merged_definitions[label_id] = update.to_domain(label_id, current_definition)

    return setting.model_copy(deep=True, update={"model_label_definitions": merged_definitions})


def apply_model_label_group_definitions(
    setting: UserSetting,
    updates: dict[ModelLabelGroupId, ModelLabelGroupDefinitionUpdate] | None,
) -> UserSetting:
    if updates is None:
        return setting.model_copy(deep=True, update={"model_label_group_definitions": None})

    existing_definitions = setting.model_label_group_definitions or {}
    merged_definitions: dict[ModelLabelGroupId, ModelLabelGroupDefinition] = dict(existing_definitions)

    for group_id, update in updates.items():
        current_definition = existing_definitions.get(group_id)
        merged_definitions[group_id] = update.to_domain(group_id, current_definition)

    return setting.model_copy(deep=True, update={"model_label_group_definitions": merged_definitions})


def delete_model_label_groups(
    setting: UserSetting,
    group_ids: list[ModelLabelGroupId] | None,
) -> UserSetting:
    if group_ids is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "delete_model_label_group_ids cannot be null")

    group_id_set = set(group_ids)
    group_definitions = dict(setting.model_label_group_definitions or {})
    for group_id in group_id_set:
        group_definitions.pop(group_id, None)

    label_definitions = {
        label_id: definition.model_copy(update={"group_id": None})
        if definition.group_id in group_id_set
        else definition
        for label_id, definition in (setting.model_label_definitions or {}).items()
    }

    return setting.model_copy(
        deep=True,
        update={
            "model_label_group_definitions": group_definitions,
            "model_label_definitions": label_definitions if setting.model_label_definitions is not None else None,
        },
    )


def delete_model_labels(
    setting: UserSetting,
    label_ids: list[ModelLabelId] | None,
) -> UserSetting:
    if label_ids is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "delete_model_label_ids cannot be null")

    label_id_set = set(label_ids)
    definitions = dict(setting.model_label_definitions or {})
    for label_id in label_id_set:
        definitions.pop(label_id, None)

    settings = {
        model_id: model_setting.model_copy(
            update={"label_ids": [label_id for label_id in model_setting.label_ids if label_id not in label_id_set]}
        )
        for model_id, model_setting in (setting.model_preferences or {}).items()
    }

    return setting.model_copy(
        deep=True,
        update={
            "model_label_definitions": definitions,
            "model_preferences": settings if setting.model_preferences is not None else None,
        },
    )


def merge_model_labels(
    setting: UserSetting,
    merge_commands: list[ModelLabelMerge] | None,
) -> UserSetting:
    if merge_commands is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "merge_model_labels cannot be null")

    updated_setting = setting
    for command in merge_commands:
        updated_setting = _merge_one_model_label(updated_setting, command)
    return updated_setting


def _merge_model_preference_labels(
    model_setting: ModelSetting,
    source_label_ids: set[ModelLabelId],
    target_label_id: ModelLabelId,
) -> ModelSetting:
    next_label_ids: list[ModelLabelId] = []
    should_add_target = False
    for label_id in model_setting.label_ids:
        if label_id in source_label_ids:
            should_add_target = True
            continue
        if label_id not in next_label_ids:
            next_label_ids.append(label_id)
    if should_add_target and target_label_id not in next_label_ids:
        next_label_ids.append(target_label_id)
    return model_setting.model_copy(update={"label_ids": next_label_ids})


def _merge_one_model_label(setting: UserSetting, command: ModelLabelMerge) -> UserSetting:
    definitions = dict(setting.model_label_definitions or {})
    if command.target_label_id not in definitions:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "target model label does not exist")

    source_label_id_set = set(command.source_label_ids)
    for label_id in source_label_id_set:
        definitions.pop(label_id, None)

    settings: dict[ModelAnnotationKey, ModelSetting] = {}
    for model_id, model_setting in (setting.model_preferences or {}).items():
        settings[model_id] = _merge_model_preference_labels(
            model_setting,
            source_label_id_set,
            command.target_label_id,
        )

    return setting.model_copy(
        deep=True,
        update={
            "model_label_definitions": definitions,
            "model_preferences": settings if setting.model_preferences is not None else None,
        },
    )
