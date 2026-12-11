"""Tests for persisted provider configuration validation."""

from datetime import UTC, datetime

import pytest

from filomesa.infrastructure.database.config_models import ProviderConfig
from filomesa.infrastructure.server.startup_provider_diagnostics import validate_provider_config


def test_validate_provider_config_rejects_invalid_domain_values_after_provider_type_check() -> None:
    now = datetime.now(UTC)
    config = ProviderConfig(
        id="primary",
        name="Primary",
        provider_type="openai_compatible",
        base_url="http://provider.example/v1",
        timeout_seconds=30,
        model_management_url=None,
        stream_first_token_timeout_seconds=20,
        stream_inter_chunk_timeout_seconds=40,
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    with pytest.raises(ValueError, match="stream_inter_chunk_timeout_seconds"):
        validate_provider_config(config)


def test_validate_provider_config_checks_model_load_timeout_from_persisted_model() -> None:
    valid_config = ProviderConfig(
        id="primary",
        name="Primary",
        provider_type="openai_compatible",
        base_url="http://provider.example/v1",
        timeout_seconds=30,
        model_management_url=None,
        stream_first_token_timeout_seconds=20,
        stream_inter_chunk_timeout_seconds=20,
        stream_model_load_timeout_seconds=-1,
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    config = valid_config.model_copy(update={"stream_model_load_timeout_seconds": -1})

    with pytest.raises(ValueError, match="stream_model_load_timeout_seconds"):
        validate_provider_config(config)
