"""Representative E2E tests for multi-tab stream terminal convergence."""

from __future__ import annotations

import re
from uuid import UUID

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_fresh_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate

from .helpers import (
    create_session,
    edit_and_submit_via_ui,
    ensure_model_selected,
    message_list,
    new_tab_from,
    send,
    send_and_expect_persisted_stream,
    session_url,
    session_url_with_model,
    stream_response_diagnostic,
    wait_for_canonical_history_text,
)


@pytest.mark.e2e
def test_send_terminal_converges_the_other_tab_to_canonical_history(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Tab A's persisted send terminal publishes a cross-tab hint and tab B converges through
    canonical history, not by copying tab A's transient stream buffer.
    """
    "normal-send-terminal-saved-visible"
    provider = configured_e2e_openai_provider
    prompt = "t06 multi tab send terminal prompt"
    answer = "t06 multi tab send terminal answer"
    provider.set_script(prompt, [answer])

    tab_a = page
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(tab_a, provider.wire_model_id)
    session_id, _revision = create_session(tab_a, frontend_url, "t06 send convergence")
    tab_a.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    ensure_model_selected(tab_a, provider.wire_model_id)
    tab_b = new_tab_from(tab_a)
    tab_b.goto(session_url(frontend_url, session_id))
    expect(tab_b.locator("textarea").last).to_be_visible(timeout=20_000)

    stream_response = send_and_expect_persisted_stream(tab_a, prompt)
    expect(message_list(tab_a).get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
    try:
        wait_for_canonical_history_text(tab_a, frontend_url, session_id, answer)
    except AssertionError as error:
        raise AssertionError(f"{error} {stream_response_diagnostic(stream_response)}") from error

    expect(message_list(tab_b).get_by_text(prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(message_list(tab_b).get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_stop_commit_partial_converges_the_other_tab_to_canonical_history(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    """Tab A's stop/finalize terminal commits the partial assistant and tab B converges to
    that canonical partial through the cross-tab recovery path.
    """
    "stop-partial-terminal-saved-visible"
    provider = configured_e2e_openai_provider
    prompt = "t06 multi tab stop partial prompt"
    partial = "t06 multi tab stopped partial answer"
    stop_gate = script_gate
    provider.set_script(prompt, [partial, stop_gate, " t06 chunk after stop"])

    tab_a = page
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(tab_a, provider.wire_model_id)
    session_id, _revision = create_session(tab_a, frontend_url, "t06 stop convergence")
    tab_a.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    ensure_model_selected(tab_a, provider.wire_model_id)
    tab_b = new_tab_from(tab_a)
    tab_b.goto(session_url(frontend_url, session_id))
    expect(tab_b.locator("textarea").last).to_be_visible(timeout=20_000)

    send(tab_a, prompt)
    expect(message_list(tab_a).get_by_text(partial)).to_be_visible(timeout=20_000)
    with tab_a.expect_response(
        lambda response: (
            response.request.method == "POST" and re.search(r"/messages/.+/stop$", response.url) is not None
        ),
        timeout=10_000,
    ) as stop_response_info:
        tab_a.locator('button[title="Stop"]').click()
    stop_response = stop_response_info.value
    assert stop_response.ok, f"stop API failed: {stop_response.status} {stop_response.text()}"
    body = stop_response.json()
    assert body["status"] == "terminal-complete"
    assert body["terminal_result"]["partial"] is True
    assert body["selected_message_id"] is not None
    stop_gate.release()  # stop observed; let the mock handler exit (tail write is dropped)

    wait_for_canonical_history_text(tab_a, frontend_url, session_id, partial)
    expect(message_list(tab_b).get_by_text(prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(message_list(tab_b).get_by_text(partial)).to_be_visible(timeout=20_000)


# This two-tab scenario performs two persisted streams; under xdist its setup can
# outlast the shared 30s call timeout before the bounded response wait completes.
@pytest.mark.timeout(60)
@pytest.mark.e2e
def test_edit_and_submit_terminal_stays_pending_and_blocks_stale_mutation(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Tab A's edit-and-submit terminal stays pending while its revision blocks stale writes.

    The sibling branch does not replace tab B's visible branch before explicit apply. A persisted
    mutation from tab B while it still holds the pre-convergence revision is rejected instead of
    silently overwriting tab A's result.
    """
    provider = configured_e2e_openai_provider
    original_prompt = "z09 multi tab edit original prompt"
    original_answer = "z09 multi tab edit original answer"
    edited_prompt = "z09 multi tab edit edited prompt"
    edited_answer = "z09 multi tab edit edited answer"
    provider.set_script(original_prompt, [original_answer])
    provider.set_script(edited_prompt, [edited_answer])

    tab_a = page
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(tab_a, provider.wire_model_id)
    send(tab_a, original_prompt)
    expect(tab_a).to_have_url(re.compile(r".*/chat/[0-9a-f-]{36}(?:\?.*)?$"), timeout=20_000)
    session_id = UUID(tab_a.url.rsplit("/", 1)[-1].split("?", 1)[0])
    expect(message_list(tab_a).get_by_text(original_answer, exact=True)).to_be_visible(timeout=20_000)
    expect(message_list(tab_a).locator('[data-streaming="true"]')).not_to_be_attached(timeout=20_000)
    wait_for_canonical_history_text(tab_a, frontend_url, session_id, original_answer)

    tab_b = new_tab_from(tab_a)
    tab_b.goto(session_url(frontend_url, session_id))
    expect(message_list(tab_b).get_by_text(original_prompt, exact=True).first).to_be_visible(timeout=20_000)
    expect(message_list(tab_b).get_by_text(original_answer, exact=True)).to_be_visible(timeout=20_000)

    pre_edit_response = tab_b.request.get(
        f"{frontend_url}/api/sessions/{session_id}/metadata",
        headers=get_page_csrf_headers(tab_b),
    )
    assert pre_edit_response.ok, pre_edit_response.text()
    pre_edit_revision = pre_edit_response.json()["revision"]

    edit_stream_response = edit_and_submit_via_ui(tab_a, original_prompt, edited_prompt)
    expect(message_list(tab_a).get_by_text(edited_prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(message_list(tab_a).get_by_text(edited_answer, exact=True)).to_be_visible(timeout=20_000)
    try:
        wait_for_canonical_history_text(tab_a, frontend_url, session_id, edited_answer)
    except AssertionError as error:
        raise AssertionError(f"{error} {stream_response_diagnostic(edit_stream_response)}") from error

    indicator = tab_b.get_by_test_id("remote-change-indicator")
    expect(indicator).to_be_visible(timeout=20_000)
    expect(message_list(tab_b).get_by_text(original_prompt, exact=True).first).to_be_visible(timeout=5_000)
    expect(message_list(tab_b).get_by_text(original_answer, exact=True)).to_be_visible(timeout=5_000)
    expect(message_list(tab_b).get_by_text(edited_answer, exact=True)).not_to_be_visible(timeout=5_000)

    stale_mutation = tab_b.request.patch(
        f"{frontend_url}/api/sessions/{session_id}",
        headers=get_page_csrf_headers(tab_b),
        data={"title": "z09 stale tab b title", "expected_revision": pre_edit_revision},
    )
    assert stale_mutation.status == 409, stale_mutation.text()
    assert stale_mutation.json()["error_code"] == "error.chat.sessionRevisionConflict"
    expect(indicator).to_be_visible(timeout=5_000)
    expect(message_list(tab_b).get_by_text(original_prompt, exact=True).first).to_be_visible(timeout=5_000)
