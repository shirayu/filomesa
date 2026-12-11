"""Pause-state tracking, event parsing, manager transitions, and 503 attribution."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest
from openai import APIConnectionError, InternalServerError

from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.providers.error_handler import OpenAIErrorHandler
from filomesa.infrastructure.providers.inference_pause import InferencePauseState, InferencePauseTracker
from filomesa.infrastructure.providers.model_manager import ModelManager
from filomesa.infrastructure.providers.model_status_events import parse_model_status_line, parse_pause_changed_line
from tests.unit.infrastructure.providers.llama_swap_pause_fixtures import (
    OTHER_503_JSON_BODY,
    PAUSED_HTML_BODY,
    PAUSED_JSON_BODY,
    PAUSED_TEXT_BODY,
    pause_changed_line,
)
from tests.unit.infrastructure.providers.model_status_stream_helpers import (
    cancelled_context_manager,
    entry,
    make_stalled_stream_response,
    make_stream_response,
    model_status_line,
)

_ENVELOPE_PREFIX = 'data: {"type": "pauseChanged", "data": '


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (pause_changed_line(True), True),
        (pause_changed_line(False), False),
        (pause_changed_line("true"), None),
        (pause_changed_line(1), None),
        (pause_changed_line(None), None),
        (_ENVELOPE_PREFIX + '"not json"}', None),
        (_ENVELOPE_PREFIX + '"{}"}', None),
        (_ENVELOPE_PREFIX + '"[true]"}', None),
        (_ENVELOPE_PREFIX + "{}}", None),
        ('data: {"type": "profileChanged", "data": "{\\"paused\\": true}"}', None),
        ("data: not json", None),
        ("event: ping", None),
    ],
)
def test_parse_pause_changed_line(line: str, expected: bool | None) -> None:
    assert parse_pause_changed_line(line) is expected


def test_model_status_line_is_not_a_pause_event_and_vice_versa() -> None:
    assert parse_pause_changed_line(model_status_line([entry("a", "ready")])) is None
    assert parse_model_status_line(pause_changed_line(True)) is None


def test_parsed_status_reports_local_ids_and_aliases_only() -> None:
    line = model_status_line(
        [
            entry("local-a", "ready", aliases=["alias-a"]),
            entry("peer-b", "ready", peerID="peer1"),
        ]
    )
    parsed = parse_model_status_line(line)
    assert parsed is not None
    assert parsed.local_model_ids == {"local-a", "alias-a"}


def test_tracker_transitions() -> None:
    tracker = InferencePauseTracker()
    assert tracker.state is InferencePauseState.UNKNOWN
    tracker.connection_established()
    tracker.observe_local_models(frozenset({"a"}))
    assert tracker.state is InferencePauseState.ACTIVE  # upstream older than the feature never sends pauseChanged
    assert tracker.paused_model_ids() == []
    tracker.observe_paused(True)
    assert tracker.paused_model_ids() == ["a"]
    assert tracker.is_model_paused("a")
    assert not tracker.is_model_paused("peer-model")
    tracker.connection_lost()
    assert tracker.state is InferencePauseState.UNKNOWN
    assert tracker.paused_model_ids() == []
    assert not tracker.is_model_paused("a")
    tracker.connection_established()
    tracker.observe_paused(False)
    assert tracker.state is InferencePauseState.ACTIVE


@pytest.fixture
def httpx_client() -> MagicMock:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock()
    return client


async def _collect(manager: ModelManager) -> list[Any]:
    results: list[Any] = []
    with patch("asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(asyncio.CancelledError):
            async for update in manager.stream_model_status():
                results.append(update)
    return results


@pytest.mark.asyncio
async def test_initial_pause_transition_and_resume_are_published(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    status = model_status_line([entry("local", "ready"), entry("remote", "ready", peerID="p")])
    httpx_client.stream.side_effect = [
        make_stream_response([pause_changed_line(True), status, pause_changed_line(False), pause_changed_line(True)]),
        cancelled_context_manager(),
    ]
    results = await _collect(manager)
    # pauseChanged before the first modelStatus has nothing to re-publish; the status frame carries it.
    assert [r.paused_model_ids for r in results] == [["local"], [], ["local"], []]
    assert [r.ready_model_ids for r in results] == [["local", "remote"]] * 3 + [[]]
    assert [r.catalog_refresh_required for r in results] == [True, False, False, False]
    # Clean EOF ends the connection, so the confirmed value no longer applies.
    assert not manager.is_model_paused("local")


@pytest.mark.asyncio
async def test_malformed_pause_event_keeps_confirmed_value(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    status = model_status_line([entry("local", "ready")])
    httpx_client.stream.side_effect = [
        make_stream_response([status, pause_changed_line(True), pause_changed_line("false"), status]),
        cancelled_context_manager(),
    ]
    results = await _collect(manager)
    assert [r.paused_model_ids for r in results] == [[], ["local"], ["local"], []]


@pytest.mark.asyncio
async def test_old_upstream_without_pause_events_is_not_paused(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    httpx_client.stream.side_effect = [
        make_stream_response([model_status_line([entry("local", "ready")])]),
        cancelled_context_manager(),
    ]
    results = await _collect(manager)
    assert [r.paused_model_ids for r in results] == [[]]
    assert not manager.is_model_paused("local")


@pytest.mark.asyncio
async def test_transport_failure_clears_pause_and_reconnect_reconfirms(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    status = model_status_line([entry("local", "ready")])
    httpx_client.stream.side_effect = [
        make_stream_response([pause_changed_line(True), status]),
        make_stream_response([status, pause_changed_line(False)]),
        cancelled_context_manager(),
    ]
    results = await _collect(manager)
    assert [r.paused_model_ids for r in results] == [["local"], [], [], []]
    assert not manager.is_model_paused("local")


@pytest.mark.asyncio
async def test_stale_pause_is_not_kept_after_failure(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    status = model_status_line([entry("local", "ready")])
    failing = MagicMock()
    failing.__aenter__ = AsyncMock(side_effect=httpx2.ConnectError("down"))
    failing.__aexit__ = AsyncMock(return_value=False)
    httpx_client.stream.side_effect = [
        make_stream_response([status, pause_changed_line(True)]),
        failing,
        cancelled_context_manager(),
    ]
    results = await _collect(manager)
    assert [r.paused_model_ids for r in results] == [[], ["local"], [], []]
    assert results[-1].loading_models is None  # failure frame retains loading state, never a pause
    assert not manager.is_model_paused("local")


@pytest.mark.asyncio
async def test_idle_read_timeout_publishes_pause_clear_snapshot(httpx_client: MagicMock) -> None:
    manager = ModelManager("https://models.test", httpx_client)
    status = model_status_line([entry("local", "ready")])
    httpx_client.stream.side_effect = [
        make_stalled_stream_response([status, pause_changed_line(True)]),
        cancelled_context_manager(),
    ]

    with patch("filomesa.infrastructure.providers.model_manager.MODEL_MANAGER_SSE_LINE_TIMEOUT_SECONDS", 0.001):
        results = await _collect(manager)

    assert [result.paused_model_ids for result in results] == [[], ["local"], []]
    assert not manager.is_model_paused("local")


def _server_error(body: object, *, status_code: int = 503) -> InternalServerError:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    return InternalServerError(str(status_code), response=httpx2.Response(status_code, request=request), body=body)


def _convert(error: Exception, *, paused: bool) -> AppException:
    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", inference_paused=paused)
    return exc_info.value


def test_paused_json_envelope_503_for_paused_local_model_is_inference_paused() -> None:
    exc = _convert(_server_error(PAUSED_JSON_BODY), paused=True)
    assert exc.error_code == ChatErrorCode.INFERENCE_PAUSED
    assert exc.context["status_code"] == 503


def test_non_503_error_is_not_attributed_to_inference_pause() -> None:
    exc = _convert(_server_error(PAUSED_JSON_BODY, status_code=502), paused=True)

    assert exc.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc.context["status_code"] == 502


@pytest.mark.parametrize(
    "body",
    [PAUSED_JSON_BODY, PAUSED_TEXT_BODY, PAUSED_HTML_BODY, OTHER_503_JSON_BODY, None],
)
def test_503_without_observed_pause_keeps_existing_classification(body: object) -> None:
    assert _convert(_server_error(body), paused=False).error_code == ExternalApiErrorCode.OPENAI_ERROR


@pytest.mark.parametrize("body", [PAUSED_TEXT_BODY, PAUSED_HTML_BODY, OTHER_503_JSON_BODY, None])
def test_paused_state_alone_does_not_claim_other_503_payloads(body: object) -> None:
    assert _convert(_server_error(body), paused=True).error_code == ExternalApiErrorCode.OPENAI_ERROR


def test_connection_error_is_not_attributed_to_pause() -> None:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    exc = _convert(APIConnectionError(request=request), paused=True)
    assert exc.error_code == ChatErrorCode.MODEL_UNAVAILABLE


def test_chat_path_never_asks_upstream_for_text_plain_or_html() -> None:
    """The adapter's SDK client sends a JSON Accept, so llama-swap answers with the JSON envelope."""
    from openai import AsyncOpenAI

    accept = AsyncOpenAI(api_key="k", base_url="https://models.test/v1").default_headers["Accept"]
    assert accept == "application/json"


class _PausedReader:
    def __init__(self, paused: set[str]) -> None:
        self._paused = paused

    def is_model_paused(self, provider_model_id: str) -> bool:
        return provider_model_id in self._paused


async def _stream_errors(model: str, reader: _PausedReader, body: object) -> dict[str, Any]:
    import json

    from filomesa.domain.value_objects.chat_request import ChatStreamRequest
    from filomesa.domain.value_objects.message_role import MessageRole
    from filomesa.domain.value_objects.provider_message import ProviderMessage
    from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
    from filomesa.presentation.streaming import serialize_chat_stream_event
    from tests.unit.infrastructure.providers.streaming_handler_test_helpers import build_api_payload

    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=_server_error(body))
    handler = StreamingChatHandler(client, inference_pause_reader=reader)
    request = ChatStreamRequest(model=model, messages=[ProviderMessage(role=MessageRole.USER, text_content="hi")])
    frames = [serialize_chat_stream_event(e) async for e in handler.stream_chat(request, build_api_payload(request))]
    return json.loads(frames[0].removeprefix("data: "))["error"]


@pytest.mark.asyncio
async def test_stream_503_for_paused_local_model_reports_inference_paused() -> None:
    error = await _stream_errors("local", _PausedReader({"local"}), PAUSED_JSON_BODY)
    assert error["error_code"] == "error.chat.inferencePaused"
    assert error["type"] == "model_error"


@pytest.mark.asyncio
async def test_stream_503_for_peer_model_keeps_generic_classification() -> None:
    error = await _stream_errors("peer-model", _PausedReader({"local"}), PAUSED_JSON_BODY)
    assert error["error_code"] == "error.externalApi.openaiError"
    assert error["type"] == "api_error"
