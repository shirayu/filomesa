"""Regression tests for bounded multi-tab E2E polling helpers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from tests.e2e.multi_tab import helpers

SESSION_ID = UUID("00000000-0000-0000-0000-000000000007")
FRONTEND_URL = "http://frontend"


def _response(*, status: int, body: str) -> SimpleNamespace:
    return SimpleNamespace(ok=status < 400, status=status, text=lambda: body)


def test_polling_request_timeout_is_bounded_and_diagnostic(monkeypatch: pytest.MonkeyPatch) -> None:
    request_get = Mock(
        side_effect=[
            _response(status=503, body='{"error":"export unavailable"}'),
            _response(status=200, body='{"revision":4}'),
            PlaywrightTimeoutError("metadata request timed out"),
        ]
    )
    page = SimpleNamespace(request=SimpleNamespace(get=request_get))
    clock_values = iter((100.0, 100.0, 101.0, 102.0, 103.0))
    monkeypatch.setattr(helpers.time, "monotonic", lambda: next(clock_values))
    monkeypatch.setattr(
        helpers,
        "get_page_csrf_headers",
        lambda _page: {"X-CSRF-Token": "test"},  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType] - fake page has no static type
    )

    with pytest.raises(AssertionError) as error:
        helpers.wait_for_canonical_history_text(page, FRONTEND_URL, SESSION_ID, "answer")  # pyright: ignore[reportArgumentType] - fake page exercises request timeout

    message = str(error.value)
    assert "operation=metadata" in message
    assert f"endpoint={FRONTEND_URL}/api/sessions/{SESSION_ID}/metadata" in message
    assert f"session_id={SESSION_ID}" in message
    assert "timeout_ms=17000" in message
    assert 'last_response=status=503 ok=false body={"error":"export unavailable"}' in message
    assert 'last_probe=status=200 ok=true body={"revision":4}' in message
    assert "last_metadata=timeout after 17000ms" in message
    assert [call.kwargs["timeout"] for call in request_get.call_args_list] == [19000, 18000, 17000]


def test_polling_success_passes_remaining_deadline_to_request(monkeypatch: pytest.MonkeyPatch) -> None:
    request_get = Mock(return_value=_response(status=200, body='{"answer":"answer"}'))
    page = SimpleNamespace(request=SimpleNamespace(get=request_get))
    clock_values = iter((100.0, 100.0, 100.5))
    monkeypatch.setattr(helpers.time, "monotonic", lambda: next(clock_values))
    monkeypatch.setattr(
        helpers,
        "get_page_csrf_headers",
        lambda _page: {"X-CSRF-Token": "test"},  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType] - fake page has no static type
    )

    helpers.wait_for_canonical_history_text(page, FRONTEND_URL, SESSION_ID, "answer")  # pyright: ignore[reportArgumentType] - fake page exercises request timeout

    assert request_get.call_args.kwargs["timeout"] == 19500
