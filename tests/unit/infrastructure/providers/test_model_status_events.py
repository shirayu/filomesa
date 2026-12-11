"""llama-swap modelStatus parsing and observable catalog identity tests."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest

from filomesa.infrastructure.providers.model_manager import ModelManager
from filomesa.infrastructure.providers.model_status_events import parse_model_status_line as _parse_sse_line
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


# ---------------------------------------------------------------------------
# _parse_sse_line unit tests
# ---------------------------------------------------------------------------


def test_parse_sse_line_returns_ready_models() -> None:
    import json

    data = json.dumps(
        {
            "type": "modelStatus",
            "data": json.dumps(
                [
                    entry("mixtral", "ready"),
                    entry("llama3", "loading"),
                    entry("phi3", "ready"),
                ]
            ),
        }
    )
    line = f"data: {data}"
    result = _parse_sse_line(line)
    assert result is not None
    assert result.ready_model_ids == ["mixtral", "phi3"]


def test_parse_sse_line_skips_non_data_prefix() -> None:
    assert _parse_sse_line("event: ping") is None
    assert _parse_sse_line(": comment") is None
    assert _parse_sse_line("") is None


def test_parse_sse_line_skips_unknown_type() -> None:
    import json

    data = json.dumps({"type": "configReload", "data": "[]"})
    assert _parse_sse_line(f"data: {data}") is None


def test_parse_sse_line_returns_none_on_invalid_json() -> None:
    assert _parse_sse_line("data: not-json") is None


def test_parse_sse_line_returns_none_on_invalid_inner_json() -> None:
    import json

    data = json.dumps({"type": "modelStatus", "data": "not-a-list"})
    assert _parse_sse_line(f"data: {data}") is None


def test_parse_sse_line_empty_list() -> None:
    import json

    data = json.dumps({"type": "modelStatus", "data": "[]"})
    parsed = _parse_sse_line(f"data: {data}")
    assert parsed is not None
    assert parsed.ready_model_ids == []
    assert parsed.identity == ()


# ---------------------------------------------------------------------------
# Observable catalog identity (literal upstream fixture, manually specified expectations)
# ---------------------------------------------------------------------------

# Copied from the task-owned reference fixture, a manually authored literal conforming to
# mostlygeek/llama-swap at commit 163fd1df4a00a7311c98f7b07c5eb44f91d75ae7 (apiModel/modelStatus).
_REFERENCE_FIXTURE = Path(__file__).parents[3] / "fixtures" / "llama_swap_model_status" / "model-status-reference.json"


def _reference_models() -> list[dict[str, Any]]:
    import json

    envelope = json.loads(_REFERENCE_FIXTURE.read_text(encoding="utf-8"))
    assert envelope["type"] == "modelStatus"
    return json.loads(envelope["data"])


def _local(models: list[dict[str, Any]]) -> dict[str, Any]:
    return models[0]


async def _refresh_flags(httpx_client: MagicMock, payloads: list[list[dict[str, Any]]]) -> list[bool]:
    """Stream payloads over one connection and return each yielded refresh obligation."""
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.stream.side_effect = [
        make_stream_response([model_status_line(models) for models in payloads]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    return [r.catalog_refresh_required for r in results]


@pytest.mark.asyncio
async def test_reference_fixture_baseline_is_initial_refresh_with_local_ready_id(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.stream.side_effect = [
        make_stream_response([model_status_line(_reference_models())]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    assert pairs(results) == [(["local-a"], True)]


def _add_local(models: list[dict[str, Any]]) -> None:
    models.append(entry("local-b", "", name="B"))


def _remove_peer(models: list[dict[str, Any]]) -> None:
    models.pop()


def _set(key: str, value: Any) -> Callable[[list[dict[str, Any]]], None]:
    def _apply(models: list[dict[str, Any]]) -> None:
        _local(models)[key] = value

    return _apply


def _change_peer_id(models: list[dict[str, Any]]) -> None:
    models[1]["peerID"] = "peer-b"


def _change_peer_model_id(models: list[dict[str, Any]]) -> None:
    models[1]["id"] = "peer-a/model-c"


def _remove_alias(models: list[dict[str, Any]]) -> None:
    _local(models)["aliases"] = ["alias-a"]


def _flip_capability(models: list[dict[str, Any]]) -> None:
    _local(models)["capabilities"]["vision"] = False


def _add_capability(models: list[dict[str, Any]]) -> None:
    _local(models)["capabilities"]["reasoning"] = True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutate",
    [
        _add_local,
        _remove_peer,
        _set("name", "Local A2"),
        _set("description", "Reference model "),  # whitespace is observable
        _set("unlisted", True),
        _set("id", "local-renamed"),
        _change_peer_id,
        _change_peer_model_id,
        _set("aliases", ["alias-a", "alias-b", "alias-c"]),
        _remove_alias,
        _flip_capability,
        _add_capability,
        _set("context_length", 4096),
    ],
)
async def test_observable_identity_change_requires_refresh(
    httpx_client: MagicMock, mutate: Callable[[list[dict[str, Any]]], None]
) -> None:
    changed = _reference_models()
    mutate(changed)
    assert await _refresh_flags(httpx_client, [_reference_models(), changed]) == [True, True]


def _reverse_models(models: list[dict[str, Any]]) -> None:
    models.reverse()


def _reverse_aliases(models: list[dict[str, Any]]) -> None:
    _local(models)["aliases"].reverse()


def _reverse_capabilities(models: list[dict[str, Any]]) -> None:
    _local(models)["capabilities"] = {"function_calling": True, "vision": True}


def _runtime_state(models: list[dict[str, Any]]) -> None:
    _local(models)["state"] = "stopped"


def _runtime_ready_since(models: list[dict[str, Any]]) -> None:
    _local(models)["readySince"] = "2026-10-13T09:00:00Z"


def _runtime_uptime(models: list[dict[str, Any]]) -> None:
    _local(models)["uptimeMs"] = 99


def _runtime_progress(models: list[dict[str, Any]]) -> None:
    _local(models)["loadingProgress"] = 50
    _local(models)["loadingMessage"] = "loading"


def _explicit_empty_peer_optionals(models: list[dict[str, Any]]) -> None:
    models[1].update({"aliases": [], "capabilities": {}, "context_length": 0})


def _null_peer_optionals(models: list[dict[str, Any]]) -> None:
    models[1].update({"aliases": None, "capabilities": None, "context_length": None})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutate",
    [
        _reverse_models,
        _reverse_aliases,
        _reverse_capabilities,
        _runtime_state,
        _runtime_ready_since,
        _runtime_uptime,
        _runtime_progress,
        _explicit_empty_peer_optionals,
        _null_peer_optionals,
    ],
)
async def test_non_observable_difference_does_not_require_refresh(
    httpx_client: MagicMock, mutate: Callable[[list[dict[str, Any]]], None]
) -> None:
    changed = _reference_models()
    mutate(changed)
    assert await _refresh_flags(httpx_client, [_reference_models(), changed]) == [True, False]


@pytest.mark.asyncio
async def test_runtime_only_ready_projection_still_follows_state(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    stopped = _reference_models()
    _runtime_state(stopped)
    httpx_client.stream.side_effect = [
        make_stream_response([model_status_line(_reference_models()), model_status_line(stopped)]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    assert pairs(results) == [(["local-a"], True), ([], False)]


def _duplicate_key(models: list[dict[str, Any]]) -> None:
    models.append(dict(models[0], name="duplicate"))


def _missing_required(models: list[dict[str, Any]]) -> None:
    del _local(models)["unlisted"]


def _invalid_required_type(models: list[dict[str, Any]]) -> None:
    _local(models)["unlisted"] = "false"


def _invalid_optional_primitive(models: list[dict[str, Any]]) -> None:
    _local(models)["context_length"] = "8192"


def _invalid_alias_primitive(models: list[dict[str, Any]]) -> None:
    _local(models)["aliases"] = ["alias-a", 3]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutate",
    [_duplicate_key, _missing_required, _invalid_required_type, _invalid_optional_primitive, _invalid_alias_primitive],
)
async def test_malformed_snapshot_is_ignored_and_consumes_no_initialization(
    httpx_client: MagicMock, mutate: Callable[[list[dict[str, Any]]], None]
) -> None:
    malformed = _reference_models()
    mutate(malformed)
    assert await _refresh_flags(httpx_client, [malformed, _reference_models()]) == [True]


@pytest.mark.asyncio
async def test_valid_empty_first_snapshot_requires_refresh_without_ready_ids(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.stream.side_effect = [
        make_stream_response([model_status_line([]), model_status_line([])]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    assert pairs(results) == [([], True), ([], False)]


@pytest.mark.asyncio
async def test_unrelated_events_do_not_consume_initialization(httpx_client: MagicMock) -> None:
    import json

    manager = ModelManager("https://models.test", httpx_client)
    unrelated = f"data: {json.dumps({'type': 'metrics', 'data': '[]'})}"
    httpx_client.stream.side_effect = [
        make_stream_response([unrelated, model_status_line(_reference_models())]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    assert pairs(results) == [(["local-a"], True)]


@pytest.mark.asyncio
async def test_clean_eof_reconnect_resets_identity(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    line = model_status_line(_reference_models())
    httpx_client.stream.side_effect = [
        make_stream_response([line]),
        make_stream_response([line, line]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    assert [r.catalog_refresh_required for r in results] == [True, True, False]


@pytest.mark.asyncio
async def test_transport_failure_yields_empty_without_refresh_and_reconnect_resets_identity(
    httpx_client: MagicMock,
) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    failing = MagicMock()
    failing.__aenter__ = AsyncMock(side_effect=httpx2.ConnectError("refused"))
    failing.__aexit__ = AsyncMock(return_value=False)
    line = model_status_line(_reference_models())
    httpx_client.stream.side_effect = [
        make_stream_response([line]),
        failing,
        make_stream_response([line]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with patch("asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(asyncio.CancelledError):
            async for update in manager.stream_model_status():
                results.append(update)
    assert pairs(results) == [(["local-a"], True), ([], False), (["local-a"], True)]
