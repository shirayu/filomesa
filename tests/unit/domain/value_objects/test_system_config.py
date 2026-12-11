"""Tests for MediaSettings text attachment limit invariants."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.model_selector_settings import (
    ContextWindowOverride,
    ModelSelectorSettings,
)
from filomesa.domain.value_objects.system_config import (
    AuthSettings,
    LiteLLMCatalogSettings,
    MediaSettings,
    SystemConfig,
)


def test_litellm_catalog_settings_accepts_absolute_https_url() -> None:
    settings = LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")

    assert settings.fetch_url == "https://example.test/catalog.json"


@pytest.mark.parametrize("fetch_url", ["http://example.test/catalog.json", "/catalog.json", "https://"])
def test_litellm_catalog_settings_rejects_non_https_url(fetch_url: str) -> None:
    with pytest.raises(ValidationError, match="fetch_url must be an absolute HTTPS URL"):
        LiteLLMCatalogSettings(fetch_url=fetch_url)


class TestMediaSettingsMessageTextLimit:
    """Tests for the message-wide inline text limit."""

    def test_defaults_satisfy_invariant(self) -> None:
        settings = MediaSettings()
        assert settings.message_text_max_bytes == 1_048_576
        assert "text_attachment_max_count" not in settings.model_dump()

    def test_accepts_configured_message_text_limit(self) -> None:
        settings = MediaSettings(message_text_max_bytes=1_000)
        assert settings.message_text_max_bytes == 1_000

    def test_rejects_extra_fields(self) -> None:
        with pytest.raises(ValidationError):
            MediaSettings.model_validate({"unknown_field": True})


@pytest.mark.parametrize("quality", [1, 100])
def test_media_quality_accepts_contract_boundaries(quality: int) -> None:
    assert MediaSettings(small_image_quality=quality).small_image_quality == quality


@pytest.mark.parametrize("quality", [0, 101])
def test_media_quality_rejects_values_outside_contract(quality: int) -> None:
    with pytest.raises(ValidationError):
        MediaSettings(small_image_quality=quality)


def test_system_config_serializes_model_selector_settings() -> None:
    config = SystemConfig(model_selector=ModelSelectorSettings())

    payload = config.model_dump(mode="json")
    restored = SystemConfig.model_validate(payload)

    assert payload["model_selector"] == {"context_window_overrides": []}
    assert restored.model_selector.context_window_overrides == []


def test_system_config_round_trips_context_window_overrides() -> None:
    config = SystemConfig(
        model_selector=ModelSelectorSettings(
            context_window_overrides=[ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=8000)]
        )
    )

    payload = config.model_dump(mode="json")
    restored = SystemConfig.model_validate(payload)

    assert payload["model_selector"]["context_window_overrides"] == [
        {"model_id": "openai/gpt-4", "context_window_tokens": 8000}
    ]
    assert restored.model_selector.context_window_overrides[0].model_id == "openai/gpt-4"
    assert restored.model_selector.context_window_overrides[0].context_window_tokens == 8000


@pytest.mark.parametrize(
    "payload",
    [
        {"algorithm": "legacy-algorithm"},
        {"access_token_expire_seconds": 321},
        {"keys": {"secret_key": "legacy"}},
    ],
)
def test_auth_settings_rejects_pre_session_auth_payload(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        AuthSettings.model_validate(payload)


def test_auth_settings_round_trips_current_payload() -> None:
    settings = AuthSettings(access_session_expire_seconds=321)

    assert AuthSettings.model_validate(settings.model_dump()) == settings


def test_auth_settings_accepts_existing_instance() -> None:
    settings = AuthSettings()

    assert AuthSettings.model_validate(settings) is settings


def test_auth_settings_rejects_non_mapping_input() -> None:
    with pytest.raises(ValidationError):
        AuthSettings.model_validate("legacy-auth-settings")


def test_system_config_rejects_non_mapping_input() -> None:
    with pytest.raises(ValidationError):
        SystemConfig.model_validate("legacy-system-config")
