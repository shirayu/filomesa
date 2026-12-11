"""Tests for ProviderConfig domain entity."""

from datetime import UTC, datetime
from typing import Any

import pytest

from filomesa.domain.entities.provider_config import RESERVED_PROVIDER_IDS, ProviderConfig


class TestProviderConfig:
    """Test cases for ProviderConfig entity."""

    @pytest.fixture
    def base_data(self) -> dict[str, Any]:
        """Base provider config data for tests."""
        return {
            "id": "provider-1",
            "name": "Test Provider",
            "provider_type": "openai_compatible",
            "base_url": "https://example.com",
            "timeout_seconds": 30,
            "model_management_url": None,
            "is_active": True,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

    def test_activate_sets_active_true(self, base_data: dict[str, Any]) -> None:
        """activate should set is_active to True and return self."""
        config = ProviderConfig(**base_data)
        config.is_active = False

        result = config.activate()

        assert result is config
        assert config.is_active is True

    def test_deactivate_sets_active_false(self, base_data: dict[str, Any]) -> None:
        """deactivate should set is_active to False and return self."""
        config = ProviderConfig(**base_data)
        config.is_active = True

        result = config.deactivate()

        assert result is config
        assert config.is_active is False

    def test_stream_inter_chunk_timeout_seconds_exceeds_timeout_raises(self, base_data: dict[str, Any]) -> None:
        """stream_inter_chunk_timeout_seconds greater than timeout_seconds should raise ValueError."""
        data = dict(base_data)
        data["timeout_seconds"] = 10
        data["stream_inter_chunk_timeout_seconds"] = 20

        with pytest.raises(ValueError, match="stream_inter_chunk_timeout_seconds"):
            ProviderConfig(**data)

    def test_stream_model_load_timeout_defaults_to_health_check_timeout(self, base_data: dict[str, Any]) -> None:
        """The model-load timeout defaults to llama-swap's health-check timeout."""
        config = ProviderConfig(**base_data)

        assert config.stream_model_load_timeout_seconds == 120

    def test_stream_model_load_timeout_accepts_explicit_value(self, base_data: dict[str, Any]) -> None:
        """The model-load timeout can be configured independently."""
        data = dict(base_data)
        data["stream_model_load_timeout_seconds"] = 240

        config = ProviderConfig(**data)

        assert config.stream_model_load_timeout_seconds == 240

    @pytest.mark.parametrize("reserved_id", sorted(RESERVED_PROVIDER_IDS))
    def test_reserved_ids_raise_value_error(self, base_data: dict[str, Any], reserved_id: str) -> None:
        """Reserved provider IDs should raise ValueError."""
        data = dict(base_data)
        data["id"] = reserved_id

        with pytest.raises(ValueError, match="reserved"):
            ProviderConfig(**data)
