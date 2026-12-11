"""Update user setting use case."""

from typing import Any

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_parameter_view import ChatParameterViewSettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.identifiers import (
    DurationSeconds,
    UserId,
)
from filomesa.domain.value_objects.media_cleanup_policy import (
    DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
    derive_effective_media_cleanup_policy,
)
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.user_setting_common import UserSettingSnapshotResponse, build_user_setting_snapshot
from filomesa.usecase.user_setting_field_updates import (
    apply_chat_group_submodel,
    apply_model_settings,
    apply_notification_settings,
    delete_model_settings,
)
from filomesa.usecase.user_setting_labels import (
    apply_model_label_definitions,
    apply_model_label_group_definitions,
    delete_model_label_groups,
    delete_model_labels,
    merge_model_labels,
)
from filomesa.usecase.user_setting_update_requests import (
    UpdateAttachmentsSettingUseCaseRequest,
    UpdateChatSettingUseCaseRequest,
    UpdateDisplaySettingUseCaseRequest,
    UpdateMediaCleanupSettingUseCaseRequest,
    UpdateModelRuntimeSettingUseCaseRequest,
    UpdateModelUserMetadataUseCaseRequest,
    UpdateNotificationsSettingUseCaseRequest,
    UpdateUserSettingUseCaseRequest,
    UpdateUserSettingUseCaseRequestBase,
)

_GROUP_FIELD_OWNERS: dict[str, str] = {
    "timezone": "display",
    "composer_text_draft_persistence_enabled": "chat",
    "auto_save_workflow_execution_history_enabled": "chat",
    "reasoning_effort_default": "chat",
    "long_text_paste_auto_attach_threshold_bytes": "attachments",
    "client_image_resize_enabled": "attachments",
    "default_model": "model_runtime",
}

_CHAT_SUBMODEL_FIELDS = frozenset(
    {"title_generation", "session_display", "export", "chat_model_view", "chat_parameter_view"}
)


def _preserve_unspecified_title_generation_context_limit(
    incoming: ChatTitleGenerationSettings,
    existing: ChatTitleGenerationSettings,
) -> ChatTitleGenerationSettings:
    if "title_generation_context_max_chars" in incoming.model_fields_set:
        return incoming
    return incoming.model_copy(
        update={"title_generation_context_max_chars": existing.title_generation_context_max_chars}
    )


def _preserve_unspecified_history_range_pinned(
    incoming: ChatParameterViewSettings,
    existing: ChatParameterViewSettings,
) -> ChatParameterViewSettings:
    if "history_range_pinned" in incoming.model_fields_set:
        return incoming
    return incoming.model_copy(update={"history_range_pinned": existing.history_range_pinned})


def _apply_chat_settings_submodel(
    setting: UserSetting,
    field_name: str,
    value: Any | None,
) -> UserSetting:
    if field_name == "title_generation" and value is not None:
        value = _preserve_unspecified_title_generation_context_limit(value, setting.chat.title_generation)
    if field_name == "chat_parameter_view" and value is not None:
        value = _preserve_unspecified_history_range_pinned(value, setting.chat.chat_parameter_view)
    return apply_chat_group_submodel(setting, field_name, value)


__all__ = [
    "UpdateAttachmentsSettingUseCaseRequest",
    "UpdateChatSettingUseCaseRequest",
    "UpdateDisplaySettingUseCaseRequest",
    "UpdateMediaCleanupSettingUseCaseRequest",
    "UpdateModelRuntimeSettingUseCaseRequest",
    "UpdateModelUserMetadataUseCaseRequest",
    "UpdateNotificationsSettingUseCaseRequest",
    "UpdateUserSettingUseCaseRequest",
    "UpdateUserSettingUseCase",
    "UpdateUserSettingUseCaseResponse",
]


class UpdateUserSettingUseCaseResponse(UserSettingSnapshotResponse):
    """Update user setting response."""


class UpdateUserSettingUseCase(BaseUseCase[UpdateUserSettingUseCaseRequestBase, UpdateUserSettingUseCaseResponse]):
    """Use case for updating user setting."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        media_settings: MediaSettings,
        pending_retention_seconds: DurationSeconds,
        provider_registry: ProviderRegistryInterface | None = None,
    ):
        """Initialize with unit of work and media settings."""
        self._uow = unit_of_work
        self._media = media_settings
        self._pending_retention_seconds = pending_retention_seconds
        self._provider_registry = provider_registry

    async def execute(self, request: UpdateUserSettingUseCaseRequestBase) -> UpdateUserSettingUseCaseResponse:
        """Execute the update user setting use case."""
        async with self._uow:
            try:
                await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id)
                setting = await self._load_or_create_setting(request.user_id)
                request = await self._normalize_model_request(request, "default_model")
                request = await self._normalize_title_generation_model_request(request)
                updated_entity = self._apply_updates(request, setting)
                self._validate_title_generation_model(updated_entity)
                system_config = await self._uow.system_config.get()
                system_policy = (
                    system_config.media_cleanup_policy
                    if system_config is not None
                    else DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY
                )
                effective_media_cleanup_policy = derive_effective_media_cleanup_policy(
                    system_policy,
                    updated_entity.media_cleanup.media_cleanup_policy,
                )
                stored = await self._uow.user_setting_command.upsert(updated_entity)
                await self._uow.commit()
                return build_user_setting_snapshot(
                    UpdateUserSettingUseCaseResponse,
                    setting=stored,
                    media=self._media,
                    pending_retention_seconds=self._pending_retention_seconds,
                    system_policy=system_policy,
                    effective_media_cleanup_policy=effective_media_cleanup_policy,
                )
            except ValueError as e:
                raise AppException(ServerErrorCode.INTERNAL_ERROR, str(e)) from e

    async def _normalize_model_request(
        self,
        request: UpdateUserSettingUseCaseRequestBase,
        field_name: str,
    ) -> UpdateUserSettingUseCaseRequestBase:
        model_id = getattr(request, field_name, None)
        if not request.is_field_set(field_name) or model_id is None:
            return request
        identifier = ModelIdentifier.parse(model_id)
        if self._provider_registry is not None:
            identifier = await self._provider_registry.resolve_identifier_async(identifier)
        elif identifier.is_default_provider():
            identifier = ModelIdentifier.from_provider_model_id("primary", identifier.provider_model_id)
        return request.model_copy(update={field_name: identifier.to_wire_value()})

    async def _normalize_title_generation_model_request(
        self,
        request: UpdateUserSettingUseCaseRequestBase,
    ) -> UpdateUserSettingUseCaseRequestBase:
        title_generation = getattr(request, "title_generation", None)
        if not request.is_field_set("title_generation") or title_generation is None:
            return request
        model_id = title_generation.title_generation_model_id
        if model_id is None:
            return request
        identifier = ModelIdentifier.parse(model_id)
        if self._provider_registry is not None:
            identifier = await self._provider_registry.resolve_identifier_async(identifier)
        elif identifier.is_default_provider():
            identifier = ModelIdentifier.from_provider_model_id("primary", identifier.provider_model_id)
        updated_title_generation = title_generation.model_copy(
            update={"title_generation_model_id": identifier.to_wire_value()}
        )
        return request.model_copy(update={"title_generation": updated_title_generation})

    def _validate_title_generation_model(self, setting: UserSetting) -> None:
        title_generation = setting.chat.title_generation
        if title_generation.title_generation_model_enabled and title_generation.title_generation_model_id is None:
            raise AppException(
                ValidationErrorCode.FIELD_REQUIRED,
                "title_generation_model_id is required when title_generation_model_enabled is true",
            )

    async def _load_or_create_setting(self, user_id: UserId) -> UserSetting:
        read_result = await self._uow.user_setting_query.get_by_user_id(user_id)
        if read_result is None:
            return UserSetting(user_id=user_id)
        return read_result.setting

    def _apply_updates(
        self,
        request: UpdateUserSettingUseCaseRequestBase,
        setting: UserSetting,
    ) -> UserSetting:
        updated_setting = setting
        for field_name in request.__class__.model_fields:
            updated_setting = self._apply_single_field(request, updated_setting, field_name)
        return updated_setting

    def _apply_single_field(
        self,
        request: UpdateUserSettingUseCaseRequestBase,
        setting: UserSetting,
        field_name: str,
    ) -> UserSetting:
        if field_name == "user_id":
            self._validate_user_id(request, setting)
            return setting

        if not request.is_field_set(field_name):
            return setting

        value = getattr(request, field_name)
        if field_name == "model_preferences":
            return apply_model_settings(setting, value)
        if field_name == "delete_model_preference_keys":
            return delete_model_settings(setting, value)
        if field_name == "model_label_definitions":
            return apply_model_label_definitions(setting, value)
        if field_name == "model_label_group_definitions":
            return apply_model_label_group_definitions(setting, value)
        if field_name == "delete_model_label_ids":
            return delete_model_labels(setting, value)
        if field_name == "delete_model_label_group_ids":
            return delete_model_label_groups(setting, value)
        if field_name == "merge_model_labels":
            return merge_model_labels(setting, value)
        if field_name == "notification_settings":
            return apply_notification_settings(setting, value)
        if field_name in _CHAT_SUBMODEL_FIELDS:
            return _apply_chat_settings_submodel(setting, field_name, value)
        if field_name == "media_cleanup_policy":
            updated_media_cleanup = setting.media_cleanup.model_copy(update={field_name: value})
            return setting.model_copy(deep=True, update={"media_cleanup": updated_media_cleanup})

        group_name = _GROUP_FIELD_OWNERS.get(field_name)
        if group_name is None:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, f"Unhandled user setting field: {field_name}")

        group = getattr(setting, group_name)
        updated_group = group.model_copy(update={field_name: value})
        return setting.model_copy(deep=True, update={group_name: updated_group})

    def _validate_user_id(
        self,
        request: UpdateUserSettingUseCaseRequestBase,
        setting: UserSetting,
    ) -> None:
        if request.is_field_set("user_id") and request.user_id != setting.user_id:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "user_id cannot be updated")
