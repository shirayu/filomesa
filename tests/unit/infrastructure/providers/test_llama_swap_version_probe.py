"""Failure classification for llama-swap /api/version acquisition."""

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.infrastructure.providers.llama_swap_version import LlamaSwapVersionProbe, classify_version_payload


def _response(body: object, *, status_code: int = 200) -> MagicMock:
    response = MagicMock(spec=httpx2.Response)
    response.status_code = status_code
    response.json.return_value = body
    return response


def _unknown(reason: str, version: str | None = None) -> dict[str, object]:
    return {"actual_version": version, "eligibility": "unknown", "minimum_supported_version": "v278", "reason": reason}


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({}, _unknown("version_missing")),
        ({"version": None}, _unknown("version_missing")),
        ({"version": ""}, _unknown("version_missing")),
        ({"version": "  "}, _unknown("version_missing")),
        ({"version": 263}, _unknown("version_malformed_response")),
        ({"version": ["v263"]}, _unknown("version_malformed_response")),
        (["v263"], _unknown("version_malformed_response")),
        ("v263", _unknown("version_malformed_response")),
        ({"version": "dev"}, _unknown("version_unparseable", "dev")),
    ],
)
def test_classify_version_payload_unknown_shapes(payload: object, expected: dict[str, object]) -> None:
    assert classify_version_payload(payload).model_dump(mode="json") == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("client_behavior", "reason"),
    [
        ({"return_value": _response({"version": "v263"}, status_code=401)}, "version_upstream_unavailable"),
        ({"return_value": _response({"version": "v263"}, status_code=500)}, "version_upstream_unavailable"),
        ({"side_effect": httpx2.TimeoutException("slow")}, "version_timeout"),
        ({"side_effect": httpx2.ConnectError("down")}, "version_upstream_unavailable"),
        ({"side_effect": ValueError("not json")}, "version_malformed_response"),
    ],
)
async def test_probe_maps_expected_failures_without_raising(client_behavior: dict[str, Any], reason: str) -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(**client_behavior)

    result = await LlamaSwapVersionProbe("https://models.test", client, api_key="secret").probe()

    assert result.model_dump(mode="json") == _unknown(reason)


@pytest.mark.asyncio
async def test_probe_sends_credentials_only_when_configured_and_reports_success() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=_response({"version": "v278"}))

    keyed = await LlamaSwapVersionProbe("https://models.test/", client, api_key="secret").probe()
    await LlamaSwapVersionProbe("https://models.test", client).probe()

    assert keyed.eligibility.value == "supported"
    assert client.get.await_args_list[0].args == ("https://models.test/api/version",)
    assert client.get.await_args_list[0].kwargs["headers"] == {"Authorization": "Bearer secret"}
    assert client.get.await_args_list[1].kwargs["headers"] == {}


@pytest.mark.asyncio
async def test_probe_without_client_is_unavailable_and_cancellation_propagates() -> None:
    unconfigured = await LlamaSwapVersionProbe(None, None).probe()
    assert unconfigured.reason == "version_upstream_unavailable"

    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(side_effect=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await LlamaSwapVersionProbe("https://models.test", client).probe()


@pytest.mark.parametrize(
    ("url", "has_client", "expected"),
    [
        ("https://models.test", True, True),
        (None, True, False),
        ("https://models.test", False, False),
    ],
)
def test_supported_requires_url_and_client(url: str | None, has_client: bool, expected: bool) -> None:
    client = MagicMock(spec=httpx2.AsyncClient) if has_client else None

    assert LlamaSwapVersionProbe(url, client).supported is expected
