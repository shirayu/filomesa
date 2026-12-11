"""Tests for admin settings request validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from filomesa.presentation.schemas.requests.admin import (
    ApiKeyUpdate,
    UpdateLlmProviderSettingsRequest,
)
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest


def test_llm_provider_update_request_requires_owned_fields() -> None:
    with pytest.raises(ValidationError):
        UpdateLlmProviderSettingsRequest.model_validate(
            {
                "provider_type": "openai_compatible",
                "base_url": "http://llm:8000/v1",
                "api_key": {"mode": "keep"},
                "timeout_seconds": 60,
            }
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"mode": "set"},
        {"mode": "keep", "value": "unused-key"},
        {"mode": "clear", "value": "unused-key"},
    ],
)
def test_api_key_update_rejects_value_that_does_not_match_mode(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ApiKeyUpdate.model_validate(payload)


def test_internal_system_config_request_rejects_non_mapping_input() -> None:
    with pytest.raises(ValidationError):
        UpdateSystemConfigInternalRequest.model_validate("legacy-system-config")
