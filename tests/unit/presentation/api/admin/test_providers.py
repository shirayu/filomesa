"""Tests for provider admin endpoints helpers."""

from datetime import datetime

import pytest

from filomesa.domain.entities.provider_config import RESERVED_PROVIDER_IDS, ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.api.providers import _convert_provider_response, _ensure_not_reserved


def test_convert_provider_response_maps_fields() -> None:
    """_convert_provider_response should map ProviderConfig fields to response."""
    created_at = datetime(2024, 1, 1)
    updated_at = datetime(2024, 1, 2)
    provider = ProviderConfig(
        id="openai",
        name="OpenAI",
        provider_type="openai_compatible",
        base_url="https://api.openai.com",
        timeout_seconds=45,
        model_management_url="https://api.openai.com/models",
        is_active=False,
        created_at=created_at,
        updated_at=updated_at,
    )

    response = _convert_provider_response(provider)

    assert response.id == "openai"
    assert response.name == "OpenAI"
    assert response.provider_type == "openai_compatible"
    assert response.base_url == "https://api.openai.com"
    assert response.timeout_seconds == 45
    assert response.model_management_url == "https://api.openai.com/models"
    assert response.is_active is False
    assert response.created_at == created_at
    assert response.updated_at == updated_at


@pytest.mark.parametrize("provider_id", sorted(RESERVED_PROVIDER_IDS))
def test_ensure_not_reserved_rejects_reserved(provider_id: str) -> None:
    """_ensure_not_reserved should raise for reserved IDs."""
    with pytest.raises(AppException) as exc_info:
        _ensure_not_reserved(provider_id)

    assert exc_info.value.error_code == ProviderErrorCode.RESERVED_PROVIDER_ID


def test_ensure_not_reserved_allows_custom_id() -> None:  # lint: allow-no-assert - non-reserved id must pass
    """_ensure_not_reserved should allow non-reserved IDs."""
    _ensure_not_reserved("custom-provider")
