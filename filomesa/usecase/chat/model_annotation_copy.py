"""Use cases for user-confirmed model annotation copy."""

from __future__ import annotations

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ModelAnnotationKey, ModelLabelId, UserId
from filomesa.domain.value_objects.model_annotation_copy import (
    ModelAnnotationCopyConflictPolicy,
    ModelAnnotationCopyRequest,
    ModelAnnotationCopyResult,
    ModelAnnotationCopyTargetResult,
    ModelAnnotationField,
)
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_identity import build_model_annotation_key
from filomesa.domain.value_objects.model_setting import ModelSetting
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class CopyModelAnnotationUseCaseRequest(UseCaseRequest):
    """Request for manually copying one model annotation to other models."""

    user_id: UserId
    command: ModelAnnotationCopyRequest


class CopyModelAnnotationUseCaseResponse(UseCaseResponse):
    """Response for a manual annotation copy command."""

    setting: UserSetting
    result: ModelAnnotationCopyResult


class CopyModelAnnotationUseCase(BaseUseCase[CopyModelAnnotationUseCaseRequest, CopyModelAnnotationUseCaseResponse]):
    """Copy or merge a user-owned model annotation into another canonical key."""

    def __init__(self, unit_of_work: UnitOfWorkInterface, provider_registry: ProviderRegistryInterface):
        self._uow = unit_of_work
        self._provider_registry = provider_registry

    async def execute(self, request: CopyModelAnnotationUseCaseRequest) -> CopyModelAnnotationUseCaseResponse:
        available_model_keys = await _list_available_model_keys(self._provider_registry)
        async with self._uow:
            await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id)
            read_result = await self._uow.user_setting_query.get_by_user_id(request.user_id)
            if read_result is None:
                setting = UserSetting(user_id=request.user_id)
            else:
                setting = read_result.setting
            updated_setting, result = _apply_annotation_copy(setting, request.command, available_model_keys)
            stored = await self._uow.user_setting_command.upsert(updated_setting)
            await self._uow.commit()
            return CopyModelAnnotationUseCaseResponse(setting=stored, result=result)


def _apply_annotation_copy(
    setting: UserSetting,
    command: ModelAnnotationCopyRequest,
    available_model_keys: set[ModelAnnotationKey],
) -> tuple[UserSetting, ModelAnnotationCopyResult]:
    annotations = dict(setting.model_preferences or {})
    source_annotation = annotations.get(command.source_canonical_model_key)
    if source_annotation is None:
        raise AppException(
            ValidationErrorCode.MODEL_ANNOTATION_SOURCE_NOT_FOUND,
            "source model annotation does not exist",
        )

    defined_labels: set[ModelLabelId] = set(setting.model_label_definitions or {})
    copied_targets: list[ModelAnnotationCopyTargetResult] = []
    for target_key in command.target_canonical_model_keys:
        target_annotation = annotations.get(target_key)
        if target_annotation is None and target_key not in available_model_keys:
            raise AppException(
                ValidationErrorCode.MODEL_ANNOTATION_DESTINATION_NOT_FOUND,
                "target model annotation destination does not exist",
            )

        annotations[target_key] = _merge_annotation(
            source=source_annotation,
            target=target_annotation or ModelSetting(),
            fields=command.fields,
            conflict_policy=command.conflict_policy,
            defined_labels=defined_labels,
        )
        copied_targets.append(
            ModelAnnotationCopyTargetResult(
                target_canonical_model_key=target_key,
                target_annotation_fields=list(command.fields),
            )
        )

    updated_setting = setting.model_copy(
        deep=True,
        update={"model_preferences": annotations},
    )
    result = ModelAnnotationCopyResult(
        source_canonical_model_key=command.source_canonical_model_key,
        source_kind=command.source_kind,
        copied_targets=copied_targets,
    )
    return updated_setting, result


async def _list_available_model_keys(provider_registry: ProviderRegistryInterface) -> set[ModelAnnotationKey]:
    available_keys: set[ModelAnnotationKey] = set()
    for provider_id in provider_registry.list_provider_ids():
        try:
            provider = provider_registry.get(provider_id)
            models = await provider.get_available_models()
        except AppException:
            continue
        for model in models:
            model_id = getattr(model, "id", None)
            if isinstance(model_id, str) and model_id:
                wire_model_id = ModelIdentifier.from_provider_model_id(provider_id, model_id).to_wire_value()
                available_keys.add(build_model_annotation_key(wire_model_id))
    return available_keys


def _merge_annotation(
    *,
    source: ModelSetting,
    target: ModelSetting,
    fields: list[ModelAnnotationField],
    conflict_policy: ModelAnnotationCopyConflictPolicy,
    defined_labels: set[ModelLabelId],
) -> ModelSetting:
    update_data: dict[str, object] = {}
    selected_fields = set(fields)

    if ModelAnnotationField.ALIAS in selected_fields:
        update_data["alias"] = _merge_optional_text(source.alias, target.alias, conflict_policy)
    if ModelAnnotationField.NOTES in selected_fields:
        update_data["notes"] = _merge_text(source.notes, target.notes, conflict_policy)
    if ModelAnnotationField.LABEL_IDS in selected_fields:
        update_data["label_ids"] = _merge_label_ids(
            source.label_ids,
            target.label_ids,
            conflict_policy,
            defined_labels,
        )
    if ModelAnnotationField.FAVORITE in selected_fields:
        update_data["favorite"] = _merge_bool(source.favorite, target.favorite, conflict_policy)

    if not update_data:
        return target
    return target.model_copy(update=update_data)


def _merge_optional_text(
    source_value: str | None,
    target_value: str | None,
    conflict_policy: ModelAnnotationCopyConflictPolicy,
) -> str | None:
    if conflict_policy == ModelAnnotationCopyConflictPolicy.OVERWRITE:
        return source_value
    if conflict_policy == ModelAnnotationCopyConflictPolicy.SKIP and target_value:
        return target_value
    return target_value or source_value


def _merge_text(
    source_value: str,
    target_value: str,
    conflict_policy: ModelAnnotationCopyConflictPolicy,
) -> str:
    if conflict_policy == ModelAnnotationCopyConflictPolicy.OVERWRITE:
        return source_value
    if conflict_policy == ModelAnnotationCopyConflictPolicy.SKIP and target_value:
        return target_value
    return target_value or source_value


def _merge_label_ids(
    source_label_ids: list[ModelLabelId],
    target_label_ids: list[ModelLabelId],
    conflict_policy: ModelAnnotationCopyConflictPolicy,
    defined_labels: set[ModelLabelId],
) -> list[ModelLabelId]:
    filtered_source = [label_id for label_id in source_label_ids if label_id in defined_labels]
    if conflict_policy == ModelAnnotationCopyConflictPolicy.OVERWRITE:
        return filtered_source
    if conflict_policy == ModelAnnotationCopyConflictPolicy.SKIP and target_label_ids:
        return target_label_ids
    merged = list(target_label_ids)
    for label_id in filtered_source:
        if label_id not in merged:
            merged.append(label_id)
    return merged


def _merge_bool(
    source_value: bool,
    target_value: bool,
    conflict_policy: ModelAnnotationCopyConflictPolicy,
) -> bool:
    if conflict_policy == ModelAnnotationCopyConflictPolicy.OVERWRITE:
        return source_value
    if conflict_policy == ModelAnnotationCopyConflictPolicy.SKIP:
        return target_value
    return target_value or source_value


__all__ = [
    "CopyModelAnnotationUseCase",
    "CopyModelAnnotationUseCaseRequest",
    "CopyModelAnnotationUseCaseResponse",
]
