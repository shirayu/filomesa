"""ModelManager tests covering supports_performance_stats and get_performance_stats."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.infrastructure.providers.model_manager import ModelManager


@pytest.fixture
def httpx_client() -> MagicMock:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock()
    client.post = AsyncMock()
    return client


@pytest.fixture
def model_manager(httpx_client: MagicMock) -> ModelManager:
    return ModelManager("https://models.test", httpx_client)


def test_supports_performance_stats_false_by_default(httpx_client: MagicMock) -> None:
    manager = ModelManager(model_management_url="https://models.test", httpx_client=httpx_client)
    assert manager.supports_performance_stats is False


def test_supports_performance_stats_true_when_flag_url_and_client(httpx_client: MagicMock) -> None:
    manager = ModelManager(
        model_management_url="https://models.test", httpx_client=httpx_client, supports_performance_stats=True
    )
    assert manager.supports_performance_stats is True


def test_supports_performance_stats_false_when_no_url(httpx_client: MagicMock) -> None:
    manager = ModelManager(model_management_url=None, httpx_client=httpx_client, supports_performance_stats=True)
    assert manager.supports_performance_stats is False


def test_supports_performance_stats_false_when_no_client() -> None:
    manager = ModelManager(
        model_management_url="https://models.test", httpx_client=None, supports_performance_stats=True
    )
    assert manager.supports_performance_stats is False


def _performance_response(payload: dict[str, Any]) -> MagicMock:
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


@pytest.mark.asyncio
async def test_get_performance_stats_not_configured_flag_false(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    """Flag defaults to False, so no HTTP call is made."""
    result = await model_manager.get_performance_stats()
    assert result is None
    httpx_client.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_performance_stats_not_configured_no_url() -> None:
    manager = ModelManager(model_management_url=None, httpx_client=None, supports_performance_stats=True)
    assert await manager.get_performance_stats() is None


@pytest.mark.asyncio
async def test_get_performance_stats_disabled_returns_none(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.return_value = _performance_response({"enabled": False})

    assert await manager.get_performance_stats() is None


@pytest.mark.asyncio
async def test_get_performance_stats_disabled_with_503_returns_none(httpx_client: MagicMock) -> None:
    """llama-swap returns HTTP 503 alongside {"enabled": false}; must not be treated as a fetch error."""
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    response = MagicMock()
    response.json.return_value = {"enabled": False}
    response.raise_for_status.side_effect = httpx2.HTTPStatusError(
        "503", request=MagicMock(), response=MagicMock(status_code=503)
    )
    httpx_client.get.return_value = response

    assert await manager.get_performance_stats() is None
    response.raise_for_status.assert_not_called()


@pytest.mark.asyncio
async def test_get_performance_stats_http_error_returns_none(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.side_effect = httpx2.ConnectError("refused")

    assert await manager.get_performance_stats() is None


@pytest.mark.asyncio
async def test_get_performance_stats_timeout_returns_none(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.side_effect = httpx2.TimeoutException("slow")

    assert await manager.get_performance_stats() is None


@pytest.mark.asyncio
async def test_get_performance_stats_malformed_json_returns_none(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.return_value = _performance_response({"unexpected": "shape"})

    assert await manager.get_performance_stats() is None


@pytest.mark.asyncio
async def test_get_performance_stats_cancelled_error_propagates(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.side_effect = asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await manager.get_performance_stats()


@pytest.mark.asyncio
async def test_get_performance_stats_empty_devices_and_series_has_no_data(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.return_value = _performance_response(
        {"enabled": True, "now": 1_000_000, "devices": [], "series": []}
    )

    assert await manager.get_performance_stats() is None
    httpx_client.get.assert_awaited_once_with("https://models.test/api/performance")


@pytest.mark.asyncio
async def test_get_performance_stats_negative_vram_drops_the_gpu_and_logs_the_metric(
    httpx_client: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A negative gpu.mem.used fails ByteSize's ge=0 constraint: no raise; the GPU is dropped and the log names it."""
    manager = ModelManager("https://models.test", httpx_client, supports_performance_stats=True)
    httpx_client.get.return_value = _performance_response(
        {
            "enabled": True,
            "now": 1_000_000,
            "devices": [{"id": "pci:0000:01:00.0", "kind": "gpu", "index": 0, "name": "RTX 4090"}],
            "series": [
                {"device": "pci:0000:01:00.0", "metric": "gpu.mem.used", "t": [1_000_000], "v": [-1.0]},
                {"device": "pci:0000:01:00.0", "metric": "gpu.mem.total", "t": [1_000_000], "v": [1024.0]},
            ],
        }
    )

    with caplog.at_level("WARNING"):
        assert await manager.get_performance_stats() is None

    assert "gpu.mem.used" in caplog.text
    assert "pci:0000:01:00.0" in caplog.text
