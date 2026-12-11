"""Regression tests for llama-swap config readback transport and parsing."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapReadbackStatus,
    LlamaSwapReadbackUnavailableReason,
)
from filomesa.infrastructure.providers.llama_swap_config_readback import (
    LlamaSwapConfigReadbackClient,
)
from filomesa.infrastructure.providers.model_manager import ModelManager

_FIXTURE_DIR = Path("tests/fixtures/llama_swap_config_readback")


def _fixture(name: str) -> dict[str, Any]:
    return json.loads((_FIXTURE_DIR / name).read_text())


def _response(body: object, *, status_code: int = 200) -> MagicMock:
    response = MagicMock(spec=httpx2.Response)
    response.status_code = status_code
    response.json.return_value = body
    response.raise_for_status.return_value = None
    return response


def _mcp_response(text: str) -> MagicMock:
    return _response(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "result": {"content": [{"type": "text", "text": text}]},
        }
    )


def _manager(client: MagicMock, *, api_key: str | None = "secret-key") -> ModelManager:
    return ModelManager(
        "https://models.test",
        client,
        supports_llama_swap_config_readback=True,
        api_key=api_key,
    )


def _probe_body_at_supported_floor(fixture: dict[str, Any]) -> dict[str, Any]:
    """The v264 capture's /api/version body, reported as the current supported floor.

    The MCP query contract recorded in the fixture is unchanged for every release from v264 on; only the
    reported version moves with LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION, so the capture itself stays untouched.
    """
    return {**fixture["version_probe"]["response"]["body"], "version": "v278"}


@pytest.mark.asyncio
async def test_supported_version_query_fixture_returns_typed_readback_and_request_contract() -> None:
    fixture = _fixture("v264-query.json")
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response(_probe_body_at_supported_floor(fixture)))
    client.post = AsyncMock(return_value=_response(fixture["readback_call"]["response"]["body"]))

    result = await _manager(client).get_llama_swap_config()

    assert result.model_dump(mode="json", exclude_none=True) == {
        "status": "available",
        "version": "v278",
        "health_check_timeout": {"state": "explicit", "seconds": 500},
        "global_send_loading_state": {"state": "explicit", "value": True},
        "models": {
            "qwen3": {"state": "explicit", "value": False},
            "mistral": {"state": "inherited", "value": True, "source": "global_send_loading_state"},
        },
    }
    assert client.get.await_args.args == ("https://models.test/api/version",)
    assert client.get.await_args.kwargs == {"timeout": 10.0, "headers": {"Authorization": "Bearer secret-key"}}
    post_kwargs = client.post.await_args.kwargs
    assert post_kwargs["headers"] == {
        "Authorization": "Bearer secret-key",
        "Content-Type": "application/json",
        "Mcp-Protocol-Version": "2026-07-28",
        "Mcp-Method": "tools/call",
        "Mcp-Name": "config__get_config",
    }
    assert post_kwargs["json"] == fixture["readback_call"]["request"]["body"]
    assert post_kwargs["timeout"] == 10.0


@pytest.mark.asyncio
async def test_unset_api_key_is_not_sent_to_management_or_mcp_requests() -> None:
    fixture = _fixture("v264-query.json")
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response(_probe_body_at_supported_floor(fixture)))
    client.post = AsyncMock(return_value=_response(fixture["readback_call"]["response"]["body"]))

    await _manager(client, api_key=None).get_llama_swap_config()

    assert "headers" not in client.get.await_args.kwargs
    assert "Authorization" not in client.post.await_args.kwargs["headers"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "reason"),
    [
        (401, LlamaSwapReadbackUnavailableReason.AUTH_UNAUTHORIZED),
        (403, LlamaSwapReadbackUnavailableReason.AUTH_FORBIDDEN),
        (404, LlamaSwapReadbackUnavailableReason.MCP_NOT_FOUND),
    ],
)
async def test_http_auth_and_not_found_failures_are_unavailable(
    status_code: int,
    reason: LlamaSwapReadbackUnavailableReason,
) -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response("upstream failure", status_code=status_code))
    client.post = AsyncMock()

    result = await _manager(client).get_llama_swap_config()

    assert result.status is LlamaSwapReadbackStatus.UNAVAILABLE
    assert result.reason is reason
    client.post.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("version", ["v251", "v262", "v263", "v264", "v277"])
async def test_versions_below_v278_are_unsupported_without_calling_mcp(version: str) -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response({"version": version}))
    client.post = AsyncMock()

    result = await _manager(client).get_llama_swap_config()

    assert result.reason is LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION
    assert result.version == version
    client.post.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("version", ["v278", "v999"])
async def test_v278_and_later_use_the_query_contract(version: str) -> None:
    fixture = _fixture("v264-query.json")
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response({"version": version}))
    client.post = AsyncMock(return_value=_response(fixture["readback_call"]["response"]["body"]))

    result = await _manager(client).get_llama_swap_config()

    assert result.status is LlamaSwapReadbackStatus.AVAILABLE
    assert result.version == version
    assert client.post.await_args.kwargs["json"] == fixture["readback_call"]["request"]["body"]


@pytest.mark.asyncio
async def test_timeout_and_malformed_tool_result_are_normalized() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response({"version": "v278"}))
    client.post = AsyncMock(return_value=_mcp_response("not yaml"))

    result = await _manager(client).get_llama_swap_config()

    assert result.reason is LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT
    assert result.version == "v278"

    timeout_client = MagicMock(spec=httpx2.AsyncClient)
    timeout_client.get = AsyncMock(side_effect=httpx2.TimeoutException("timed out"))
    timeout_result = await _manager(timeout_client).get_llama_swap_config()
    assert timeout_result.reason is LlamaSwapReadbackUnavailableReason.TIMEOUT


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "version"),
    [
        ({"version": "dev", "commit": "unknown"}, "dev"),
        ({"version": "v26x"}, "v26x"),
        ({"version": "\uff56263"}, "\uff56263"),
        ({"version": "v\uff12\uff16\uff13"}, "v\uff12\uff16\uff13"),
        ({"version": ""}, None),
        ({"version": 263}, None),
        ({}, None),
        (["v264"], None),
    ],
)
async def test_unknown_version_is_schema_unknown_without_calling_mcp(body: object, version: str | None) -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response(body))
    client.post = AsyncMock()

    result = await _manager(client).get_llama_swap_config()

    assert result.status is LlamaSwapReadbackStatus.UNAVAILABLE
    assert result.reason is LlamaSwapReadbackUnavailableReason.SCHEMA_UNKNOWN
    assert result.version == version
    client.post.assert_not_awaited()


@pytest.mark.asyncio
async def test_read_returns_unsupported_when_adapter_is_disabled() -> None:
    client = LlamaSwapConfigReadbackClient(None, None)

    result = await client.read()

    assert result.status is LlamaSwapReadbackStatus.UNAVAILABLE
    assert result.reason is LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (
            AppException(ServerErrorCode.INTERNAL_ERROR, "malformed"),
            LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT,
        ),
        (TypeError("malformed"), LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT),
        (httpx2.HTTPError("unavailable"), LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE),
        (RuntimeError("unexpected"), LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE),
    ],
)
async def test_read_normalizes_adapter_failures(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    reason: LlamaSwapReadbackUnavailableReason,
) -> None:
    client = LlamaSwapConfigReadbackClient("https://models.test", MagicMock(), enabled=True)
    monkeypatch.setattr(client, "_get", AsyncMock(side_effect=error))

    result = await client.read()

    assert result.status is LlamaSwapReadbackStatus.UNAVAILABLE
    assert result.reason is reason


@pytest.mark.asyncio
async def test_read_propagates_cancellation() -> None:
    client = LlamaSwapConfigReadbackClient("https://models.test", MagicMock(), enabled=True)
    client._get = AsyncMock(side_effect=asyncio.CancelledError())

    with pytest.raises(asyncio.CancelledError):
        await client.read()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    [
        [],
        [{"type": "text", "text": "one"}, {"type": "text", "text": "two"}],
    ],
)
async def test_config_tool_requires_exactly_one_text_result(content: list[dict[str, str]]) -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    client.get = AsyncMock(return_value=_response({"version": "v278"}))
    client.post = AsyncMock(return_value=_response({"jsonrpc": "2.0", "id": 2, "result": {"content": content}}))

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT


@pytest.mark.asyncio
async def test_config_tool_without_result_is_malformed() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    client.get = AsyncMock(return_value=_response({"version": "v278"}))
    client.post = AsyncMock(return_value=_response({"jsonrpc": "2.0", "id": 2}))

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT


@pytest.mark.asyncio
async def test_mcp_validation_error_is_malformed() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    client.get = AsyncMock(return_value=_response({"version": "v278"}))
    client.post = AsyncMock(return_value=_response({"result": {"content": "invalid"}}))

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT


@pytest.mark.asyncio
async def test_mcp_error_is_upstream_unavailable() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    client.get = AsyncMock(return_value=_response({"version": "v278"}))
    client.post = AsyncMock(
        return_value=_response({"jsonrpc": "2.0", "id": 2, "error": {"code": -32000, "message": "failed"}})
    )

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE


@pytest.mark.asyncio
async def test_http_server_error_is_upstream_unavailable() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    client.get = AsyncMock(return_value=_response("server error", status_code=500))

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE


@pytest.mark.asyncio
async def test_json_timeout_is_normalized_to_timeout() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    response = _response(None)
    response.json.side_effect = httpx2.TimeoutException("read timed out")
    client.get = AsyncMock(return_value=response)

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.TIMEOUT


@pytest.mark.asyncio
async def test_json_http_error_is_malformed() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    readback = LlamaSwapConfigReadbackClient("https://models.test", client, enabled=True)
    response = _response(None)
    response.raise_for_status.side_effect = httpx2.HTTPError("invalid response")
    client.get = AsyncMock(return_value=response)

    result = await readback.read()

    assert result.reason is LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT
