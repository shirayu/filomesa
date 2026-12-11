"""Tests for health check endpoint."""

from types import SimpleNamespace

import pytest

from filomesa.presentation.api import health as health_api


@pytest.mark.asyncio
async def test_get_health_returns_ok() -> None:
    result = await health_api.get_health()

    assert result.status == "ok"


@pytest.mark.asyncio
@pytest.mark.parametrize("runtime_ready", [False, None])
async def test_get_ready_returns_service_unavailable_before_startup(runtime_ready: bool | None) -> None:
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(runtime_ready=runtime_ready)))

    result = await health_api.get_ready(request)  # pyright: ignore[reportArgumentType]  # test uses a minimal request double

    assert result.status_code == 503
    assert result.body == b'{"status":"ready"}'
    assert result.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_get_ready_returns_ok_after_startup() -> None:
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(runtime_ready=True)))

    result = await health_api.get_ready(request)  # pyright: ignore[reportArgumentType]  # test uses a minimal request double

    assert result.status_code == 200
    assert result.body == b'{"status":"ready"}'
