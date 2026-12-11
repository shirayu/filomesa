"""Tests for user setting request schemas."""

import importlib

import pytest
from pydantic import BaseModel, ValidationError

from filomesa.domain.value_objects.chat_session_display import ChatSessionDisplaySettings
from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings
from filomesa.domain.value_objects.reasoning_effort import UserReasoningEffort
from filomesa.domain.value_objects.user_setting_enums import SessionOpenScrollPosition, Timezone
from filomesa.presentation.schemas.requests.user_setting import (
    UpdateChatSettingRequest,
    UpdateUserSettingRequest,
)


def _request_schema(name: str) -> type[BaseModel]:
    module = importlib.import_module("filomesa.presentation.schemas.requests.user_setting")
    schema = getattr(module, name)
    if not isinstance(schema, type) or not issubclass(schema, BaseModel):
        raise TypeError(f"{name} is not a Pydantic model")
    return schema


def _assert_schema_fields(name: str, expected_fields: set[str]) -> None:
    schema = _request_schema(name)

    assert set(schema.model_fields) == expected_fields
    assert schema.model_config.get("extra") == "forbid"


class TestUpdateUserSettingRequest:
    """Test cases for UpdateUserSettingRequest."""

    def test_is_field_set_returns_true_for_set_fields(self) -> None:
        """Test that is_field_set returns True for explicitly set fields."""
        request = UpdateUserSettingRequest(timezone=Timezone.UTC)

        assert request.is_field_set("timezone") is True

    def test_is_field_set_returns_false_for_unset_fields(self) -> None:
        """Test that is_field_set returns False for fields not set in request."""
        request = UpdateUserSettingRequest(timezone=Timezone.UTC)

        assert request.is_field_set("auto_title_generation_enabled") is False
        assert request.is_field_set("default_model") is False

    def test_is_field_set_with_none_value(self) -> None:
        """Test that is_field_set returns True even if value is None."""
        request = UpdateUserSettingRequest(default_model=None)

        assert request.is_field_set("default_model") is True

    def test_get_set_fields_returns_only_set_fields(self) -> None:
        """Test that get_set_fields returns dict of only explicitly set fields."""
        request = UpdateUserSettingRequest(
            timezone=Timezone.UTC,
            title_generation=ChatTitleGenerationSettings(auto_title_generation_enabled=True),
        )

        set_fields = request.get_set_fields()

        assert "timezone" in set_fields
        assert "title_generation" in set_fields
        assert "default_model" not in set_fields
        assert len(set_fields) == 2

    def test_get_set_fields_with_none_values(self) -> None:
        """Test that get_set_fields includes fields explicitly set to None."""
        request = UpdateUserSettingRequest(default_model=None, export=None)

        set_fields = request.get_set_fields()

        assert "default_model" in set_fields
        assert "export" in set_fields
        assert set_fields["default_model"] is None
        assert set_fields["export"] is None

    def test_get_set_fields_empty_request(self) -> None:
        """Test that get_set_fields returns empty dict for request with no fields set."""
        request = UpdateUserSettingRequest()

        set_fields = request.get_set_fields()

        assert set_fields == {}

    def test_long_text_paste_threshold_accepts_positive_bytes(self) -> None:
        request = UpdateUserSettingRequest(long_text_paste_auto_attach_threshold_bytes=16_384)

        assert request.long_text_paste_auto_attach_threshold_bytes == 16_384

    def test_long_text_paste_threshold_accepts_null_disable(self) -> None:
        request = UpdateUserSettingRequest(long_text_paste_auto_attach_threshold_bytes=None)

        assert request.is_field_set("long_text_paste_auto_attach_threshold_bytes") is True
        assert request.get_set_fields()["long_text_paste_auto_attach_threshold_bytes"] is None

    def test_long_text_paste_threshold_rejects_zero(self) -> None:
        with pytest.raises(ValidationError):
            UpdateUserSettingRequest(long_text_paste_auto_attach_threshold_bytes=0)

    def test_session_open_scroll_position_is_optional_and_closed(self) -> None:
        request = UpdateUserSettingRequest(
            session_display=ChatSessionDisplaySettings(session_open_scroll_position=SessionOpenScrollPosition.BOTTOM)
        )

        assert request.is_field_set("session_display") is True
        assert (
            request.get_set_fields()["session_display"].session_open_scroll_position == SessionOpenScrollPosition.BOTTOM
        )

    def test_chat_draft_persistence_preserves_explicit_false(self) -> None:
        request = UpdateChatSettingRequest(composer_text_draft_persistence_enabled=False)

        assert "composer_text_draft_persistence_enabled" in request.model_fields_set
        assert request.get_set_fields()["composer_text_draft_persistence_enabled"] is False

    @pytest.mark.parametrize("value", list(UserReasoningEffort))
    def test_chat_request_accepts_user_reasoning_effort_values(self, value: UserReasoningEffort) -> None:
        request = UpdateChatSettingRequest(reasoning_effort_default=value)

        assert "reasoning_effort_default" in request.model_fields_set
        assert request.reasoning_effort_default == value

    @pytest.mark.parametrize("value", ["minimal", "xhigh", "default"])
    def test_chat_request_rejects_non_user_reasoning_effort_values(self, value: str) -> None:
        with pytest.raises(ValidationError):
            UpdateChatSettingRequest.model_validate({"reasoning_effort_default": value})


class TestRegionUserSettingRequests:
    """Contract tests for region-scoped user setting request schemas."""

    def test_display_request_only_accepts_display_fields(self) -> None:
        _assert_schema_fields("UpdateDisplaySettingRequest", {"timezone"})

    def test_chat_request_only_accepts_chat_fields(self) -> None:
        _assert_schema_fields(
            "UpdateChatSettingRequest",
            {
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

    def test_attachments_request_only_accepts_attachment_fields(self) -> None:
        _assert_schema_fields(
            "UpdateAttachmentsSettingRequest",
            {
                "long_text_paste_auto_attach_threshold_bytes",
                "client_image_resize_enabled",
            },
        )

    def test_notifications_request_only_accepts_notification_fields(self) -> None:
        _assert_schema_fields("UpdateNotificationsSettingRequest", {"notification_settings"})

    def test_model_runtime_request_only_accepts_model_runtime_fields(self) -> None:
        _assert_schema_fields("UpdateModelRuntimeSettingRequest", {"default_model"})

    def test_model_user_metadata_request_only_accepts_model_metadata_fields(self) -> None:
        _assert_schema_fields(
            "UpdateModelUserMetadataRequest",
            {
                "model_preferences",
                "delete_model_preference_keys",
                "model_label_definitions",
                "model_label_group_definitions",
                "delete_model_label_ids",
                "delete_model_label_group_ids",
                "merge_model_labels",
            },
        )

    def test_region_requests_reject_unknown_fields(self) -> None:
        schema = _request_schema("UpdateDisplaySettingRequest")

        with pytest.raises(ValidationError):
            schema.model_validate({"timezone": "UTC", "default_model": "gpt-4o"})

    def test_attachments_request_preserves_bytesize_validation(self) -> None:
        schema = _request_schema("UpdateAttachmentsSettingRequest")

        with pytest.raises(ValidationError):
            schema.model_validate({"long_text_paste_auto_attach_threshold_bytes": 0})

    def test_region_request_field_sets_cover_legacy_update_fields(self) -> None:
        region_fields = set[str]()
        for schema_name in (
            "UpdateDisplaySettingRequest",
            "UpdateChatSettingRequest",
            "UpdateAttachmentsSettingRequest",
            "UpdateNotificationsSettingRequest",
            "UpdateModelRuntimeSettingRequest",
            "UpdateModelUserMetadataRequest",
        ):
            region_fields.update(_request_schema(schema_name).model_fields)

        assert region_fields == set(UpdateUserSettingRequest.model_fields)

    def test_region_request_config_is_closed_contract(self) -> None:
        schema = _request_schema("UpdateDisplaySettingRequest")

        assert schema.model_config.get("extra") == "forbid"
