"""Tests for presentation schema defaults sourced from domain contracts."""

import uuid

import pytest
from pydantic import BaseModel

from filomesa.domain.constants import MediaSettingsDefaults, UserSettingDefaults
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings, SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import SessionOpenScrollPosition
from filomesa.domain.value_objects.user_settings_groups import AttachmentsSettingsGroup
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
from filomesa.presentation.schemas.responses.admin import (
    AuthSettingsResponse,
    LiteLLMCatalogSettingsResponse,
    MediaSettingsResponse,
    ModelSelectorSettingsResponse,
    SystemSettingsResponse,
)
from filomesa.presentation.schemas.responses.user_setting import UserSettingResponse
from filomesa.usecase.system_config.whole_config import UpdateSystemConfigInput


def test_session_open_scroll_position_contract_values_and_default() -> None:
    assert {position.value for position in SessionOpenScrollPosition} == {"top", "bottom"}
    setting = UserSetting(user_id=uuid.UUID(int=0))

    assert setting.chat.session_display.session_open_scroll_position == "top"


def test_composer_text_draft_persistence_defaults_to_enabled() -> None:
    setting = UserSetting(user_id=uuid.UUID(int=0))

    assert setting.chat.composer_text_draft_persistence_enabled is True


def test_user_setting_response_media_defaults_match_domain_defaults() -> None:
    assert (
        UserSettingResponse.model_fields["client_image_resize_max_side_px"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
    )
    assert (
        UserSettingResponse.model_fields["client_image_resize_max_bytes"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
    )
    assert (
        UserSettingResponse.model_fields["client_image_resize_avif_quality_ratio"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO
    )
    assert (
        UserSettingResponse.model_fields["message_text_max_bytes"].default
        == MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES
    )
    assert (
        AttachmentsSettingsGroup.model_fields["long_text_paste_auto_attach_threshold_bytes"].default
        == UserSettingDefaults.DEFAULT_LONG_TEXT_PASTE_AUTO_ATTACH_THRESHOLD_BYTES
    )


def test_admin_media_response_defaults_match_domain_defaults() -> None:
    assert (
        MediaSettingsResponse.model_fields["client_image_resize_max_side_px"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
    )
    assert (
        MediaSettingsResponse.model_fields["active_client_image_resize_max_side_px"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
    )
    assert (
        MediaSettingsResponse.model_fields["client_image_resize_max_bytes"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
    )
    assert (
        MediaSettingsResponse.model_fields["active_client_image_resize_max_bytes"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
    )
    assert (
        MediaSettingsResponse.model_fields["client_image_resize_avif_quality_ratio"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO
    )
    assert (
        MediaSettingsResponse.model_fields["active_client_image_resize_avif_quality_ratio"].default
        == MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO
    )
    assert (
        MediaSettingsResponse.model_fields["message_text_max_bytes"].default
        == MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES
    )
    assert (
        MediaSettingsResponse.model_fields["active_message_text_max_bytes"].default
        == MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES
    )


def test_auth_settings_response_advertises_one_hour_access_session_default() -> None:
    assert AuthSettingsResponse.model_fields["access_session_expire_seconds"].default == 3600


def test_system_settings_response_advertises_never_as_media_cleanup_default() -> None:
    default = SystemSettingsResponse.model_fields["media_cleanup_policy"].default

    assert default.mode == "never"
    assert default.delayed_seconds is None


def test_defaulted_admin_response_fields_are_required_in_the_output_schema() -> None:
    auth_schema = AuthSettingsResponse.model_json_schema(mode="serialization")
    media_schema = MediaSettingsResponse.model_json_schema(mode="serialization")
    system_schema = SystemSettingsResponse.model_json_schema(mode="serialization")

    assert "access_session_expire_seconds" in auth_schema["required"]
    assert "message_text_max_bytes" in media_schema["required"]
    assert {"media", "export", "media_cleanup_policy", "model_selector", "llm_catalog"} <= set(
        system_schema["required"]
    )
    # The shipped default stays advertised next to the required marker.
    assert auth_schema["properties"]["access_session_expire_seconds"]["default"] == 3600


@pytest.mark.parametrize(
    "model",
    [
        SystemConfig,
        UpdateSystemConfigInput,
        UpdateSystemConfigInternalRequest,
        SystemSettingsResponse,
        UserSettingResponse,
    ],
)
def test_every_surface_ships_the_never_delete_admin_cleanup_policy(model: type[BaseModel]) -> None:
    field = model.model_fields["media_cleanup_policy_admin" if model is UserSettingResponse else "media_cleanup_policy"]

    default = field.get_default(call_default_factory=True)

    assert default.model_dump(mode="json") == {"mode": "never", "delayed_seconds": None}


def test_shared_settings_responses_require_fields_the_server_always_sends() -> None:
    catalog = LiteLLMCatalogSettingsResponse.model_json_schema(mode="serialization")
    selector = ModelSelectorSettingsResponse.model_json_schema(mode="serialization")

    assert set(catalog["required"]) == {"fetch_url", "ttl_seconds"}
    assert set(selector["required"]) == {"context_window_overrides"}


def test_shared_settings_request_bodies_keep_defaulted_fields_optional() -> None:
    catalog = LiteLLMCatalogSettings.model_json_schema(mode="validation")
    selector = ModelSelectorSettings.model_json_schema(mode="validation")

    assert "required" not in catalog
    assert "required" not in selector
