"""Contract tests for region-scoped user setting update requests."""

import importlib
from types import UnionType
from typing import Union, get_args, get_origin
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError

from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import Timezone
from filomesa.usecase.user_setting_update import (
    _GROUP_FIELD_OWNERS,
    UpdateDisplaySettingUseCaseRequest,
    UpdateUserSettingUseCaseRequest,
)


def _usecase_request(name: str) -> type[BaseModel]:
    module = importlib.import_module("filomesa.usecase.user_setting_update")
    schema = getattr(module, name)
    if not isinstance(schema, type) or not issubclass(schema, BaseModel):
        raise TypeError(f"{name} is not a Pydantic model")
    return schema


def _assert_usecase_request_fields(name: str, expected_fields: set[str]) -> None:
    assert set(_usecase_request(name).model_fields) == expected_fields


class TestRegionUserSettingUseCaseRequests:
    """Keep request ownership aligned with the settings regions."""

    def test_display_usecase_request_is_region_scoped(self) -> None:
        _assert_usecase_request_fields("UpdateDisplaySettingUseCaseRequest", {"user_id", "timezone"})

    def test_chat_usecase_request_is_region_scoped(self) -> None:
        _assert_usecase_request_fields(
            "UpdateChatSettingUseCaseRequest",
            {
                "user_id",
                "title_generation",
                "session_display",
                "export",
                "composer_text_draft_persistence_enabled",
                "reasoning_effort_default",
                "chat_model_view",
                "chat_parameter_view",
                "auto_save_workflow_execution_history_enabled",
            },
        )

    def test_attachments_usecase_request_is_region_scoped(self) -> None:
        _assert_usecase_request_fields(
            "UpdateAttachmentsSettingUseCaseRequest",
            {"user_id", "long_text_paste_auto_attach_threshold_bytes", "client_image_resize_enabled"},
        )

    def test_media_cleanup_usecase_request_is_region_scoped(self) -> None:
        _assert_usecase_request_fields(
            "UpdateMediaCleanupSettingUseCaseRequest",
            {"user_id", "media_cleanup_policy"},
        )

    def test_notifications_usecase_request_is_region_scoped(self) -> None:
        _assert_usecase_request_fields("UpdateNotificationsSettingUseCaseRequest", {"user_id", "notification_settings"})

    def test_model_runtime_usecase_request_is_region_scoped(self) -> None:
        _assert_usecase_request_fields("UpdateModelRuntimeSettingUseCaseRequest", {"user_id", "default_model"})

    def test_model_user_metadata_usecase_request_is_separate_from_setting_regions(self) -> None:
        _assert_usecase_request_fields(
            "UpdateModelUserMetadataUseCaseRequest",
            {
                "user_id",
                "model_preferences",
                "delete_model_preference_keys",
                "model_label_definitions",
                "model_label_group_definitions",
                "delete_model_label_ids",
                "delete_model_label_group_ids",
                "merge_model_labels",
            },
        )

    def test_region_usecase_requests_cover_legacy_update_fields(self) -> None:
        request_names = (
            "UpdateDisplaySettingUseCaseRequest",
            "UpdateChatSettingUseCaseRequest",
            "UpdateAttachmentsSettingUseCaseRequest",
            "UpdateMediaCleanupSettingUseCaseRequest",
            "UpdateNotificationsSettingUseCaseRequest",
            "UpdateModelRuntimeSettingUseCaseRequest",
            "UpdateModelUserMetadataUseCaseRequest",
        )
        region_fields = {field for name in request_names for field in _usecase_request(name).model_fields}
        assert region_fields == set(UpdateUserSettingUseCaseRequest.model_fields)


def _without_none(annotation: object) -> object:
    """Return the annotation with `None` removed from a union."""
    if get_origin(annotation) not in (UnionType, Union):
        return annotation
    members = tuple(member for member in get_args(annotation) if member is not type(None))
    return members[0] if len(members) == 1 else Union[members]  # noqa: UP007


class TestWithoutNone:
    def test_strips_none_from_optional(self) -> None:
        assert _without_none(Timezone | None) is Timezone

    def test_keeps_non_union_annotation(self) -> None:
        assert _without_none(Timezone) is Timezone

    def test_keeps_remaining_union_members(self) -> None:
        assert _without_none(int | str | None) == (int | str)


class TestRequestFieldTypesMatchGroups:
    """Request fields must carry the type of the group field they are written to.

    `model_copy(update=...)` does not validate, so a looser request type leaks into the group.
    """

    _REQUEST_NAMES = (
        "UpdateUserSettingUseCaseRequest",
        "UpdateDisplaySettingUseCaseRequest",
        "UpdateChatSettingUseCaseRequest",
        "UpdateAttachmentsSettingUseCaseRequest",
        "UpdateModelRuntimeSettingUseCaseRequest",
    )

    @pytest.mark.parametrize(("field_name", "group_name"), sorted(_GROUP_FIELD_OWNERS.items()))
    def test_request_type_matches_group_type(self, field_name: str, group_name: str) -> None:
        group_annotation = UserSetting.model_fields[group_name].annotation
        assert isinstance(group_annotation, type)
        assert issubclass(group_annotation, BaseModel)
        expected = _without_none(group_annotation.model_fields[field_name].annotation)

        checked = 0
        for request_name in self._REQUEST_NAMES:
            request_field = _usecase_request(request_name).model_fields.get(field_name)
            if request_field is None:
                continue
            assert _without_none(request_field.annotation) == expected, f"{request_name}.{field_name}"
            checked += 1
        assert checked > 0


class TestTimezoneRequestValidation:
    @pytest.mark.parametrize("request_type", [UpdateUserSettingUseCaseRequest, UpdateDisplaySettingUseCaseRequest])
    def test_invalid_timezone_is_rejected(self, request_type: type[BaseModel]) -> None:
        with pytest.raises(ValidationError):
            request_type(user_id=uuid4(), timezone="Not/AZone")

    def test_valid_timezone_string_is_converted(self) -> None:
        request = UpdateDisplaySettingUseCaseRequest.model_validate({"user_id": uuid4(), "timezone": "UTC"})
        assert request.timezone is Timezone.UTC
