"""Tests for ModelManager's llama-swap readback boundary."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.infrastructure.providers.model_manager import ModelManager


def test_request_kwargs_merges_existing_headers_with_api_key() -> None:
    manager = ModelManager("https://models.test", MagicMock(spec=httpx2.AsyncClient), api_key="secret")

    assert manager._request_kwargs(timeout=1.0) == {
        "timeout": 1.0,
        "headers": {"Authorization": "Bearer secret"},
    }
    assert manager._request_kwargs(timeout=1.0, headers={"X-Request": "value"}) == {
        "timeout": 1.0,
        "headers": {"X-Request": "value", "Authorization": "Bearer secret"},
    }


def test_supports_llama_swap_config_readback_requires_enabled_supported_client() -> None:
    configured = ModelManager(
        "https://models.test",
        MagicMock(spec=httpx2.AsyncClient),
        supports_llama_swap_config_readback=True,
    )
    unavailable = ModelManager(
        "https://models.test",
        None,
        supports_llama_swap_config_readback=True,
    )

    assert configured.supports_llama_swap_config_readback is True
    assert unavailable.supports_llama_swap_config_readback is False


@pytest.mark.asyncio
async def test_get_llama_swap_config_delegates_to_readback_client() -> None:
    manager = ModelManager("https://models.test", MagicMock(spec=httpx2.AsyncClient))
    expected = object()
    manager._readback_client.read = AsyncMock(return_value=expected)

    result = await manager.get_llama_swap_config()

    assert result is expected
    manager._readback_client.read.assert_awaited_once_with()
