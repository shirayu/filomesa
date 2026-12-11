"""Representative browser acceptance for missed chat-session change events."""

from __future__ import annotations

from urllib.parse import urlsplit
from uuid import UUID

import pytest
from playwright.sync_api import Page, Request, expect

from tests.e2e.auth_helpers import login_fresh_as_user
from tests.e2e.multi_tab.helpers import (
    create_session,
    ensure_model_selected,
    prepare_page,
    send_and_expect_canonical_persisted,
    session_url_with_model,
)
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

DROP_CHAT_SESSION_CHANGED_SCRIPT = """
(() => {
  const NativeBroadcastChannel = window.BroadcastChannel;
  if (!NativeBroadcastChannel) return;
  class DropChatSessionChangedChannel extends NativeBroadcastChannel {
    set onmessage(handler) {
      this._handler = handler;
      super.onmessage = handler
        ? (event) => {
            if (event?.data?.type === "chat.session.changed") return;
            handler(event);
          }
        : null;
    }

    get onmessage() {
      return this._handler ?? null;
    }
  }
  window.BroadcastChannel = DropChatSessionChangedChannel;
})();
"""

HIDDEN_VISIBILITY_SCRIPT = """
(() => {
  let currentState = "hidden";
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    get: () => currentState,
  });
  window.__setE2EVisibility = (nextState) => {
    currentState = nextState;
    document.dispatchEvent(new Event("visibilitychange"));
  };
})();
"""


def _request_path(request: Request) -> str:
    return urlsplit(request.url).path


def _is_runtime_history_probe(request: Request, session_id: str) -> bool:
    return request.method == "GET" and _request_path(request) == f"/api/sessions/{session_id}/runtime/history/probe"


def _is_runtime_history(request: Request, session_id: str) -> bool:
    return request.method == "GET" and _request_path(request) == f"/api/sessions/{session_id}/runtime/history"


class RecoveryRequestCounter:
    """Record production recovery requests without issuing any request itself."""

    def __init__(self, page: Page, session_id: str) -> None:
        self.page = page
        self.session_id = session_id
        self.probe_requests = 0
        self.runtime_history_requests = 0

    def _record(self, request: Request) -> None:
        if _is_runtime_history_probe(request, self.session_id):
            self.probe_requests += 1
        elif _is_runtime_history(request, self.session_id):
            self.runtime_history_requests += 1

    def __enter__(self) -> RecoveryRequestCounter:
        self.page.on("request", self._record)
        return self

    def __exit__(self, _exception_type: object, _exception: object, _traceback: object) -> None:
        self.page.remove_listener("request", self._record)


def _new_faulted_tab(page: Page, *, initially_hidden: bool = False) -> Page:
    tab = prepare_page(page.context.new_page())
    tab.add_init_script(DROP_CHAT_SESSION_CHANGED_SCRIPT)
    if initially_hidden:
        tab.add_init_script(HIDDEN_VISIBILITY_SCRIPT)
    return tab


def _prepare_two_tabs(
    page: Page,
    frontend_url: str,
    credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    *,
    initially_hidden: bool = False,
) -> tuple[Page, str]:
    login_fresh_as_user(page, frontend_url, credentials)
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(page, provider.wire_model_id)
    session_id, _revision = create_session(page, frontend_url, "Missed event acceptance")
    page.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    ensure_model_selected(page, provider.wire_model_id)

    tab_b = _new_faulted_tab(page, initially_hidden=initially_hidden)
    tab_b.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    expect(tab_b.get_by_test_id("message-list-viewport")).to_be_visible(timeout=20_000)
    return tab_b, str(session_id)


def _send_production_message(page: Page, frontend_url: str, session_id: str, prompt: str, answer: str) -> None:
    send_and_expect_canonical_persisted(page, frontend_url, UUID(session_id), prompt, answer)


@pytest.mark.e2e
def test_visible_missed_event_converges_through_production_probe(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A dropped visible hint reaches canonical UI through the production scheduler.

    Request totals are lower bounds: a slow run may also include a periodic
    probe before the recovery request completes.
    """
    provider = configured_e2e_openai_provider
    prompt = "missed event visible prompt"
    answer = "missed event visible answer"
    provider.set_script(prompt, [answer])
    tab_b, session_id = _prepare_two_tabs(page, frontend_url, worker_test_user_credentials, provider)
    try:
        counter = RecoveryRequestCounter(tab_b, session_id)
        with counter:
            _send_production_message(page, frontend_url, session_id, prompt, answer)
            with tab_b.expect_request(lambda request: _is_runtime_history_probe(request, session_id), timeout=20_000):
                pass
            with tab_b.expect_request(lambda request: _is_runtime_history(request, session_id), timeout=20_000):
                pass
            expect(tab_b.get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
        assert counter.probe_requests >= 1
        assert counter.runtime_history_requests >= 1
    finally:
        tab_b.close()


@pytest.mark.e2e
def test_hidden_missed_event_waits_for_visible_return_recovery(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A dropped hidden hint performs no polling and recovers once the tab is visible.

    The hidden-phase probe count is exact, but history request totals are not:
    slow runs may contain an unrelated request before the visibility recovery.
    """
    provider = configured_e2e_openai_provider
    prompt = "missed event hidden prompt"
    answer = "missed event hidden answer"
    provider.set_script(prompt, [answer])
    tab_b, session_id = _prepare_two_tabs(
        page,
        frontend_url,
        worker_test_user_credentials,
        provider,
        initially_hidden=True,
    )
    try:
        counter = RecoveryRequestCounter(tab_b, session_id)
        with counter:
            _send_production_message(page, frontend_url, session_id, prompt, answer)
            assert counter.probe_requests == 0
            runtime_history_requests_before_visibility = counter.runtime_history_requests
            with tab_b.expect_request(lambda request: _is_runtime_history(request, session_id), timeout=20_000):
                tab_b.evaluate("window.__setE2EVisibility('visible')")
            expect(tab_b.get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
        assert counter.runtime_history_requests >= runtime_history_requests_before_visibility + 1
    finally:
        tab_b.close()
