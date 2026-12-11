"""llama-swap startup telemetry parsing tests (literal fixture, handwritten expectations)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest

from filomesa.domain.value_objects.model_status import ModelLoadingStatus
from filomesa.infrastructure.providers.model_manager import ModelManager
from filomesa.infrastructure.providers.model_status_events import parse_model_status_line
from tests.unit.infrastructure.providers.model_status_stream_helpers import (
    cancelled_context_manager,
    entry,
    make_stream_response,
    model_status_line,
)

# Manually authored literal following mostlygeek/llama-swap at
# 163fd1df4a00a7311c98f7b07c5eb44f91d75ae7 (apiModel/modelStatus); not a captured response.
_STARTING_FIXTURE = Path(__file__).parents[3] / "fixtures" / "llama_swap_model_status" / "model-status-starting.json"


def _loading(line: str) -> list[tuple[str, float | None, str | None]]:
    parsed = parse_model_status_line(line)
    assert parsed is not None
    return [(e.provider_model_id, e.progress_fraction, e.message) for e in parsed.loading_models]


def test_starting_fixture_yields_ready_and_loading_literals() -> None:
    envelope = json.loads(_STARTING_FIXTURE.read_text(encoding="utf-8"))
    parsed = parse_model_status_line("data: " + json.dumps(envelope))
    assert parsed is not None
    assert parsed.ready_model_ids == ["ready-a"]
    assert parsed.loading_models == [
        ModelLoadingStatus(provider_model_id="starting-a", progress_fraction=0.375, message="Loading weights"),
        ModelLoadingStatus(provider_model_id="starting-b", progress_fraction=None, message="Initializing"),
        ModelLoadingStatus(provider_model_id="starting-c", progress_fraction=None, message=None),
    ]


@pytest.mark.parametrize("state", ["ready", "stopped", "stopping", "unknown", ""])
def test_non_starting_state_with_telemetry_is_not_loading(state: str) -> None:
    line = model_status_line([entry("m", state, loadingProgress=0.5, loadingMessage="x")])
    assert _loading(line) == []


@pytest.mark.parametrize(
    ("progress", "expected"),
    [(0, 0.0), (1, 1.0), (0.5, 0.5), (-0.1, None), (1.5, None), ("0.5", None), ({"a": 1}, None), (None, None)],
)
def test_progress_values_are_taken_verbatim_or_unknown(progress: Any, expected: float | None) -> None:
    line = model_status_line([entry("m", "starting", loadingProgress=progress)])
    assert _loading(line) == [("m", expected, None)]


@pytest.mark.parametrize(
    "raw", ["NaN", "Infinity", "-Infinity", "true", "false", "1e999", "2", "-1", "9" * 400, "-" + "9" * 400]
)
def test_raw_json_progress_tokens_become_unknown_without_dropping_entry(raw: str) -> None:
    inner = (
        '[{"id":"m","name":"","description":"","state":"starting","unlisted":false,"peerID":"","loadingProgress":'
        + raw
        + "}]"
    )
    line = "data: " + json.dumps({"type": "modelStatus", "data": inner})
    assert _loading(line) == [("m", None, None)]


@pytest.mark.parametrize(("message", "expected"), [("", None), (5, None), (["a"], None), (None, None), ("Hi", "Hi")])
def test_message_is_nonempty_string_or_null(message: Any, expected: str | None) -> None:
    line = model_status_line([entry("m", "starting", loadingMessage=message)])
    assert _loading(line) == [("m", None, expected)]


def test_long_message_is_preserved_by_parser() -> None:
    line = model_status_line([entry("m", "starting", loadingMessage="x" * 600)])
    assert _loading(line) == [("m", None, "x" * 600)]


def test_ready_wins_over_starting_with_same_local_id_on_distinct_peers() -> None:
    models = [entry("m", "ready"), entry("m", "starting", peerID="peer", loadingMessage="x")]
    parsed = parse_model_status_line(model_status_line(models))
    assert parsed is not None
    assert parsed.ready_model_ids == ["m"]
    assert parsed.loading_models == []


@pytest.mark.parametrize("reverse", [False, True])
def test_starting_collision_selects_smallest_peer_entry_as_a_whole(reverse: bool) -> None:
    models = [
        entry("m", "starting", peerID="b", loadingProgress=0.9, loadingMessage="from b"),
        entry("m", "starting", peerID="a", loadingMessage="from a"),
        entry("m", "starting", peerID="B", loadingProgress=0.1, loadingMessage="from B"),
    ]
    if reverse:
        models.reverse()
    parsed = parse_model_status_line(model_status_line(models))
    assert parsed is not None
    assert parsed.loading_models == [ModelLoadingStatus(provider_model_id="m", progress_fraction=0.1, message="from B")]


@pytest.mark.parametrize("reverse", [False, True])
def test_empty_peer_sorts_before_nonempty_peer(reverse: bool) -> None:
    models = [
        entry("m", "starting", peerID="a", loadingMessage="peer"),
        entry("m", "starting", peerID="", loadingMessage="local"),
    ]
    if reverse:
        models.reverse()
    assert _loading(model_status_line(models)) == [("m", None, "local")]


def test_composite_duplicate_still_rejects_snapshot() -> None:
    models = [entry("m", "starting"), entry("m", "starting")]
    assert parse_model_status_line(model_status_line(models)) is None


def test_invalid_optional_telemetry_keeps_catalog_identity_valid() -> None:
    good = parse_model_status_line(model_status_line([entry("m", "starting")]))
    odd = parse_model_status_line(model_status_line([entry("m", "starting", loadingProgress="bad", loadingMessage=3)]))
    assert good is not None and odd is not None
    assert good.identity == odd.identity


@pytest.fixture
def httpx_client() -> MagicMock:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock()
    return client


@pytest.mark.asyncio
async def test_manager_forwards_loading_and_failure_retains_it(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    failing = MagicMock()
    failing.__aenter__ = AsyncMock(side_effect=httpx2.ConnectError("refused"))
    failing.__aexit__ = AsyncMock(return_value=False)
    httpx_client.stream.side_effect = [
        make_stream_response([model_status_line([entry("s", "starting", loadingProgress=0.25, loadingMessage="go")])]),
        failing,
        make_stream_response([model_status_line([entry("s", "ready")])]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with patch("asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(asyncio.CancelledError):
            async for update in manager.stream_model_status():
                results.append(update)
    assert [r.loading_models for r in results] == [
        [ModelLoadingStatus(provider_model_id="s", progress_fraction=0.25, message="go")],
        None,
        [],
    ]
    assert [r.ready_model_ids for r in results] == [[], [], ["s"]]
    assert [r.catalog_refresh_required for r in results] == [True, False, True]


@pytest.mark.asyncio
async def test_manager_progress_only_frames_carry_no_refresh(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    lines = [model_status_line([entry("s", "starting", loadingProgress=value)]) for value in (0.1, 0.2)]
    httpx_client.stream.side_effect = [make_stream_response(lines), cancelled_context_manager()]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    assert [r.catalog_refresh_required for r in results] == [True, False]
    assert [r.loading_models[0].progress_fraction for r in results] == [0.1, 0.2]


@pytest.mark.asyncio
async def test_manager_clean_eof_reconnects_without_yielding_or_ending(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    line = model_status_line([entry("s", "starting", loadingProgress=0.5)])
    httpx_client.stream.side_effect = [
        make_stream_response([line]),
        make_stream_response([line]),
        cancelled_context_manager(),
    ]
    results: list[Any] = []
    with pytest.raises(asyncio.CancelledError):
        async for update in manager.stream_model_status():
            results.append(update)
    expected = [ModelLoadingStatus(provider_model_id="s", progress_fraction=0.5, message=None)]
    assert [r.loading_models for r in results] == [expected, expected]
    assert [r.catalog_refresh_required for r in results] == [True, True]
