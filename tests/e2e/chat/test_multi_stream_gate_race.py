"""Representative E2E coverage for same-tab stream and visible probe ordering."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, Request, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate
from tests.factories import validate_json_object

from .test_stream_backed_acceptance import (
    composer,
    create_saved_session,
    goto_saved_chat,
    message_list,
    start_message_stream,
)

pytestmark = pytest.mark.e2e_browser_oracle


def _request_path(request: Request) -> str:
    return urlsplit(request.url).path


@pytest.mark.e2e
def test_same_tab_visible_probe_does_not_block_next_stream_admission(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    """A probe captured during a local stream defers gate closure until canonical recovery."""
    "same-tab-visible-probe-local-stream-gate-race"
    provider = configured_e2e_openai_provider
    first_prompt = "multi stream gate race first prompt"
    first_answer = "multi stream gate race first answer"
    second_prompt = "multi stream gate race second prompt"
    second_answer = "multi stream gate race second answer"
    provider.set_script(first_prompt, [first_answer, script_gate, " ignored tail"])
    provider.set_script(second_prompt, [second_answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "same-tab visible probe local stream race")
    goto_saved_chat(page, frontend_url, session_id, provider)

    try:
        start_message_stream(page, first_prompt)
        expect(message_list(page).get_by_text(first_answer, exact=True)).to_be_visible(timeout=20_000)
        with page.expect_response(
            lambda response: (
                response.request.method == "GET"
                and _request_path(response.request) == f"/api/sessions/{session_id}/runtime/history/probe"
            ),
            timeout=20_000,
        ) as probe_info:
            page.wait_for_function(
                """path => performance.getEntriesByType('resource').some(
                    entry => new URL(entry.name).pathname === path
                )""",
                arg=f"/api/sessions/{session_id}/runtime/history/probe",
                timeout=20_000,
            )
        probe_payload = validate_json_object(probe_info.value.json())
        assert probe_payload.get("status") == "unsettled", probe_payload

        script_gate.release()
        expect(page.get_by_test_id("chat-send-button")).to_be_visible(timeout=20_000)
        page.evaluate("window.dispatchEvent(new Event('focus'))")

        composer(page).fill(second_prompt)
        send_button = page.get_by_test_id("chat-send-button")
        expect(send_button).to_be_enabled(timeout=20_000)
        with page.expect_response(
            lambda response: (
                response.request.method == "POST" and re.search(r"/api/sessions/.+/messages$", response.url) is not None
            ),
            timeout=20_000,
        ) as response_info:
            send_button.click()
        response = response_info.value
        assert response.status == 200, response.text()
        expect(message_list(page).get_by_text(second_answer, exact=True)).to_be_visible(timeout=20_000)
    finally:
        script_gate.release()
