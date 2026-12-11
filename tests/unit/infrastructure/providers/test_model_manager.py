"""ModelManager tests covering stream_model_status and model load/unload."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.providers.model_manager import ModelManager
from tests.unit.infrastructure.providers.model_status_stream_helpers import (
    cancelled_context_manager,
    entry,
    make_stream_response,
    model_status_line,
    pairs,
)


@pytest.fixture
def httpx_client() -> MagicMock:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock()
    client.post = AsyncMock()
    return client


@pytest.fixture
def model_manager(httpx_client: MagicMock) -> ModelManager:
    return ModelManager("https://models.test", httpx_client)


# ---------------------------------------------------------------------------
# stream_model_status integration-style tests (mocked HTTP)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stream_model_status_yields_ready_models(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    lines = [
        model_status_line([entry("mixtral", "ready"), entry("llama3", "loading")]),
        model_status_line([entry("mixtral", "ready"), entry("llama3", "ready")]),
    ]
    # First call: return lines. Second call: CancelledError to stop the while-True loop.
    httpx_client.stream.side_effect = [
        make_stream_response(lines),
        cancelled_context_manager(),
    ]

    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)

    assert pairs(results) == [(["mixtral"], True), (["mixtral", "llama3"], False)]
    assert httpx_client.stream.call_args_list[0] == (("GET", "https://models.test/api/events"), {"timeout": None})


@pytest.mark.asyncio
async def test_stream_model_status_skips_non_model_status_events(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    import json

    lines = [
        "event: ping",
        ": comment",
        f"data: {json.dumps({'type': 'configReload', 'data': '[]'})}",
        model_status_line([entry("phi3", "ready")]),
    ]
    httpx_client.stream.side_effect = [
        make_stream_response(lines),
        cancelled_context_manager(),
    ]

    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)

    assert pairs(results) == [(["phi3"], True)]


@pytest.mark.asyncio
async def test_stream_model_status_noop_when_no_url() -> None:
    manager = ModelManager(model_management_url=None, httpx_client=None)
    results: list[Any] = []
    async for update in manager.stream_model_status():
        results.append(update)
    assert results == []


@pytest.mark.asyncio
async def test_stream_model_status_noop_when_no_client() -> None:
    manager = ModelManager(model_management_url="https://models.test", httpx_client=None)
    results: list[Any] = []
    async for update in manager.stream_model_status():
        results.append(update)
    assert results == []


@pytest.mark.asyncio
async def test_stream_model_status_reconnects_after_http_error(httpx_client: MagicMock) -> None:
    """On HTTP error: yield [], sleep 3s, reconnect. Cancel after first reconnect."""
    manager = ModelManager("https://models.test", httpx_client)

    call_count = 0

    def _side_effect(*args: Any, **kwargs: Any) -> MagicMock:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            cm = MagicMock()
            cm.__aenter__ = AsyncMock(side_effect=httpx2.ConnectError("refused"))
            cm.__aexit__ = AsyncMock(return_value=False)
            return cm
        if call_count == 2:
            # Second call: return one modelStatus then stop
            lines = [model_status_line([entry("mixtral", "ready")])]
            return make_stream_response(lines)
        # Third call: stop the while-True loop
        return cancelled_context_manager()

    httpx_client.stream.side_effect = _side_effect

    results: list[Any] = []
    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        with pytest.raises(asyncio.CancelledError):
            async for update in manager.stream_model_status():
                results.append(update)

    assert pairs(results) == [([], False), (["mixtral"], True)]  # failure fallback, then initial snapshot
    mock_sleep.assert_awaited_once_with(3)


@pytest.mark.asyncio
async def test_stream_model_status_cancelled_during_sleep(httpx_client: MagicMock) -> None:
    """CancelledError during asyncio.sleep must propagate (not be swallowed)."""
    manager = ModelManager("https://models.test", httpx_client)

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(side_effect=httpx2.ConnectError("refused"))
    cm.__aexit__ = AsyncMock(return_value=False)
    httpx_client.stream.side_effect = [cm]

    async def _cancelling_sleep(_: float) -> None:
        raise asyncio.CancelledError

    with patch("asyncio.sleep", side_effect=_cancelling_sleep):
        results: list[Any] = []
        with pytest.raises(asyncio.CancelledError):
            async for update in manager.stream_model_status():
                results.append(update)

    assert pairs(results) == [([], False)]  # yielded before sleep raised


@pytest.mark.asyncio
async def test_stream_model_status_line_timeout(httpx_client: MagicMock) -> None:
    """A stalled SSE line is treated as an idle reconnect without an empty snapshot."""
    manager = ModelManager("https://models.test", httpx_client)

    async def _hanging_aiter_lines() -> AsyncIterator[str]:
        yield model_status_line([entry("mixtral", "ready")])
        await asyncio.get_event_loop().create_future()  # hang forever

    response = MagicMock()
    response.raise_for_status = MagicMock(return_value=None)
    response.aiter_lines = _hanging_aiter_lines

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=response)
    cm.__aexit__ = AsyncMock(return_value=False)
    reconnected_lines = [model_status_line([entry("mixtral", "ready"), entry("llama3", "ready")])]
    httpx_client.stream.side_effect = [
        cm,
        make_stream_response(reconnected_lines),
        cancelled_context_manager(),
    ]

    results: list[Any] = []
    with patch("filomesa.infrastructure.providers.model_manager.MODEL_MANAGER_SSE_LINE_TIMEOUT_SECONDS", 0.01):
        with patch("filomesa.infrastructure.providers.model_status_events.logger") as mock_logger:
            with pytest.raises(asyncio.CancelledError):
                async for update in manager.stream_model_status():
                    results.append(update)

    assert pairs(results) == [(["mixtral"], True), (["mixtral", "llama3"], True)]  # reconnect resets identity
    mock_logger.debug.assert_any_call("SSE line read idle timeout; reconnecting")
    assert not any(call.args == ("SSE line read timed out",) for call in mock_logger.warning.call_args_list)


# ---------------------------------------------------------------------------
# get_model_state tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_model_state_returns_matching_state(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.get.return_value = _build_response(
        {"running": [{"model": "mixtral", "state": "starting"}, {"model": "phi3", "state": "ready"}]}
    )

    result = await manager.get_model_state("mixtral")

    assert result == "starting"
    httpx_client.get.assert_awaited_once_with("https://models.test/running", timeout=3.0)


@pytest.mark.asyncio
async def test_get_model_state_returns_none_for_non_matching_model(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.get.return_value = _build_response({"running": [{"model": "phi3", "state": "ready"}]})

    result = await manager.get_model_state("mixtral")

    assert result is None


@pytest.mark.asyncio
async def test_get_model_state_normalizes_http_errors_to_none(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.get.side_effect = httpx2.HTTPError("upstream unavailable")

    result = await manager.get_model_state("mixtral")

    assert result is None


@pytest.mark.asyncio
async def test_get_model_state_is_noop_when_model_management_is_unsupported(
    httpx_client: MagicMock,
) -> None:
    manager = ModelManager(model_management_url=None, httpx_client=httpx_client)

    result = await manager.get_model_state("mixtral")

    assert result is None
    httpx_client.get.assert_not_called()


# ---------------------------------------------------------------------------
# load_model / unload_model (unchanged behaviour)
# ---------------------------------------------------------------------------


def _build_response(payload: dict[str, Any]) -> MagicMock:
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


@pytest.mark.asyncio
async def test_load_model_calls_upstream_endpoint_on_success(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.get.return_value = _build_response({})
    await model_manager.load_model("mixtral")
    httpx_client.get.assert_awaited_once_with("https://models.test/upstream/mixtral/")


@pytest.mark.asyncio
async def test_load_model_raises_app_exception_on_http_error(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.get.side_effect = httpx2.HTTPStatusError(
        "upstream failed",
        request=httpx2.Request("GET", "https://models.test/upstream/bad/"),
        response=httpx2.Response(503),
    )
    with pytest.raises(AppException) as exc_info:
        await model_manager.load_model("bad")
    assert exc_info.value.error_code == ExternalApiErrorCode.MODEL_LOAD_ERROR
    assert "bad" in (exc_info.value.message or "")
    assert exc_info.value.__cause__ is None


@pytest.mark.asyncio
async def test_load_model_raises_app_exception_on_timeout(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.get.side_effect = httpx2.TimeoutException("slow upstream")
    with pytest.raises(AppException) as exc_info:
        await model_manager.load_model("llama3")
    assert exc_info.value.error_code == ExternalApiErrorCode.MODEL_LOAD_ERROR
    assert "llama3" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_unload_model_raises_app_exception_on_timeout(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.post.side_effect = httpx2.TimeoutException("unresponsive")
    with pytest.raises(AppException) as exc_info:
        await model_manager.unload_model("phi3")
    assert exc_info.value.error_code == ExternalApiErrorCode.MODEL_UNLOAD_ERROR
    assert "phi3" in (exc_info.value.message or "")
    assert exc_info.value.__cause__ is None


@pytest.mark.asyncio
async def test_unload_model_raises_app_exception_on_http_error(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.post.side_effect = httpx2.HTTPStatusError(
        "cannot unload",
        request=httpx2.Request("POST", "https://models.test/api/models/unload/phi3"),
        response=httpx2.Response(500),
    )
    with pytest.raises(AppException) as exc_info:
        await model_manager.unload_model("phi3")
    assert exc_info.value.error_code == ExternalApiErrorCode.MODEL_UNLOAD_ERROR
    assert "phi3" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_unload_model_calls_endpoint_on_success(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.post.return_value = _build_response({})
    await model_manager.unload_model("mixtral")
    httpx_client.post.assert_awaited_once_with("https://models.test/api/models/unload/mixtral")


@pytest.mark.asyncio
async def test_load_model_not_configured_url() -> None:  # lint: allow-no-assert - unconfigured no-op contract
    manager = ModelManager(model_management_url=None, httpx_client=None)
    await manager.load_model("test-model")


@pytest.mark.asyncio
async def test_load_model_not_configured_client() -> None:  # lint: allow-no-assert - unconfigured no-op contract
    manager = ModelManager(model_management_url="https://models.test", httpx_client=None)
    await manager.load_model("test-model")


@pytest.mark.asyncio
async def test_load_model_raises_app_exception_on_unexpected_error(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.get.side_effect = RuntimeError("something went wrong")
    with pytest.raises(AppException) as exc_info:
        await model_manager.load_model("bad-model")
    assert exc_info.value.error_code == ExternalApiErrorCode.MODEL_LOAD_ERROR
    assert "bad-model" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_unload_model_not_configured_url() -> None:  # lint: allow-no-assert - unconfigured no-op contract
    manager = ModelManager(model_management_url=None, httpx_client=None)
    await manager.unload_model("test-model")


@pytest.mark.asyncio
async def test_unload_model_not_configured_client() -> None:  # lint: allow-no-assert - unconfigured no-op contract
    manager = ModelManager(model_management_url="https://models.test", httpx_client=None)
    await manager.unload_model("test-model")


@pytest.mark.asyncio
async def test_unload_model_raises_app_exception_on_unexpected_error(
    model_manager: ModelManager,
    httpx_client: MagicMock,
) -> None:
    httpx_client.post.side_effect = RuntimeError("something went wrong")
    with pytest.raises(AppException) as exc_info:
        await model_manager.unload_model("bad-model")
    assert exc_info.value.error_code == ExternalApiErrorCode.MODEL_UNLOAD_ERROR
    assert "bad-model" in (exc_info.value.message or "")


def test_model_manager_init_strips_trailing_slash() -> None:
    manager = ModelManager(model_management_url="https://models.test/", httpx_client=None)
    assert manager._model_management_url == "https://models.test"


def test_model_manager_init_none_url() -> None:
    manager = ModelManager(model_management_url=None, httpx_client=None)
    assert manager._model_management_url is None


def test_supports_model_management_true_when_url_and_client() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    manager = ModelManager(model_management_url="https://models.test", httpx_client=client)
    assert manager.supports_model_management is True


def test_supports_model_management_false_when_no_url() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    manager = ModelManager(model_management_url=None, httpx_client=client)
    assert manager.supports_model_management is False


def test_supports_model_management_false_when_no_client() -> None:
    manager = ModelManager(model_management_url="https://models.test", httpx_client=None)
    assert manager.supports_model_management is False
