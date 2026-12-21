"""E2E regression tests for user-visible chat persistence guarantees.

These tests use worker_test_user_credentials (not the shared test_user_credentials
account): each pairs a worker-specific provider (configured_e2e_openai_provider) with
model selection, and a shared account's model-runtime setting would race across
xdist workers.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from playwright.sync_api import Page, Response, Route, expect

from tests.e2e.auth_helpers import export_settled_session, login_as_user
from tests.e2e.interaction_helpers import wait_for_stable_top
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate
from tests.factories import validate_json_array, validate_json_object

SESSION_URL_RE = re.compile(r"/chat/[0-9a-f-]{36}(?:\?.*)?$")


def _composer(page: Page):
    return page.locator("textarea").last


def _send(page: Page, text: str) -> None:
    _composer(page).fill(text)
    with page.expect_response(
        lambda response: (
            response.request.method == "POST"
            and (
                "/api/chat/completions" in response.url
                or re.search(r"/api/sessions/.+/messages", response.url) is not None
            )
        ),
        timeout=10_000,
    ) as response_info:
        page.get_by_test_id("chat-send-button").click()
    assert response_info.value.status < 400


def _goto_chat(page: Page, frontend_url: str, provider: E2EOpenAIProvider) -> None:
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=10_000)


def _message_list(page: Page):
    """Scope message text assertions to the message list so sidebar previews cannot match instead."""
    return page.get_by_test_id("message-list-viewport")


def _wait_for_saved_session(page: Page) -> str:
    expect(page).to_have_url(SESSION_URL_RE, timeout=20_000)
    return page.url.rsplit("/", 1)[-1]


def _wait_for_saved_indicator(page: Page) -> None:
    expect(page.get_by_text("Saved messages")).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_split_thought_tag_stream_is_displayed_and_persisted(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A split leading thought tag reaches reasoning and answer through the full chat path."""
    provider = configured_e2e_openai_provider
    prompt = "pr19 split thought tag persistence"
    reasoning = "pr19 normalized reasoning text"
    answer = "pr19 normalized answer text"
    provider.set_script(prompt, ["<th", f"ought>{reasoning}", "</thought>", answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, prompt)
    session_id = _wait_for_saved_session(page)

    message_list = _message_list(page)
    expect(message_list.get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
    reasoning_toggle = message_list.get_by_role("button", name=re.compile(r"Reasoning"))
    expect(reasoning_toggle).to_be_visible(timeout=20_000)
    reasoning_toggle.click()
    expect(message_list.get_by_text(reasoning, exact=True)).to_be_visible(timeout=20_000)
    _wait_for_saved_indicator(page)

    export_response = export_settled_session(page, frontend_url, UUID(session_id))
    assert export_response.ok, export_response.text()
    exported_session = validate_json_object(export_response.json())
    messages = validate_json_array(exported_session.get("messages"))
    assistant_messages: list[dict[str, Any]] = []
    for message in messages:
        validated_message = validate_json_object(message)
        if validated_message.get("role") == "assistant":
            assistant_messages.append(validated_message)
    assert assistant_messages, exported_session
    parts = validate_json_array(assistant_messages[-1].get("parts"))
    exported_text: list[object] = []
    exported_reasoning: list[object] = []
    for raw_part in parts:
        part = validate_json_object(raw_part)
        if part.get("type") == "text":
            exported_text.append(part.get("text"))
        if part.get("type") == "reasoning":
            exported_reasoning.append(part.get("thinking"))
    assert exported_text == [answer]
    assert exported_reasoning == [reasoning]
    assert all(
        "<thought>" not in str(value) and "</thought>" not in str(value)
        for value in [*exported_text, *exported_reasoning]
    )

    page.reload()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{session_id}(?:\\?.*)?$"))
    message_list = _message_list(page)
    expect(message_list.get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
    message_list.get_by_role("button", name=re.compile(r"Reasoning")).click()
    expect(message_list.get_by_text(reasoning, exact=True)).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_structured_output_selection_survives_initial_chat_save(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A new chat keeps its structured output selection after autosave promotes it to a session."""
    "normal-send-terminal-saved-visible"
    "structured-output-session-promotion"
    provider = configured_e2e_openai_provider
    first_prompt = "structured output initial chat send"
    second_prompt = "structured output send after autosave"
    provider.set_script(first_prompt, ['{"ok": true}'])
    provider.set_script(second_prompt, ['{"ok": true}'])
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "response",
            "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
        },
    }
    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    page.get_by_test_id("generation-parameter-popover-trigger").click()
    structured_output = page.get_by_test_id("structured-output-section")
    structured_output.get_by_role("radio", name="JSON Schema").click()
    structured_output.get_by_role("textbox", name="JSON Schema").fill(
        '{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"]}'
    )
    page.get_by_test_id("chat-input").fill(first_prompt)
    with page.expect_response(
        lambda response: response.request.method == "POST" and "/api/chat/completions" in response.url,
        timeout=20_000,
    ) as first_response_info:
        page.get_by_test_id("chat-send-button").click()
    first_response = first_response_info.value
    assert first_response.status == 200, first_response.text()
    first_body = validate_json_object(first_response.request.post_data_json)
    assert first_body.get("response_format") == response_format
    session_id = _wait_for_saved_session(page)
    _wait_for_saved_indicator(page)
    page.get_by_test_id("chat-input").fill(second_prompt)
    with page.expect_response(
        lambda response: (
            response.request.method == "POST" and response.url.endswith(f"/api/sessions/{session_id}/messages")
        ),
        timeout=20_000,
    ) as second_response_info:
        page.get_by_test_id("chat-send-button").click()
    second_response = second_response_info.value
    assert second_response.status == 200, second_response.text()
    assert second_response.request.url.endswith(f"/api/sessions/{session_id}/messages")
    second_body = validate_json_object(second_response.request.post_data_json)
    params = validate_json_object(second_body.get("params"))
    assert params.get("response_format") == response_format
    expect(_message_list(page).get_by_text(second_prompt, exact=True)).to_be_visible(timeout=20_000)
    _wait_for_saved_indicator(page)
    page.get_by_role("link", name="New Chat", exact=True).click()
    expect(page).to_have_url(re.compile(r".*/chat(?:\?.*)?$"))
    page.get_by_test_id("generation-parameter-popover-trigger").click()
    expect(
        page.get_by_test_id("structured-output-section").get_by_role("radio", name="JSON Schema")
    ).not_to_be_checked()


def _is_persisted_stream_response(response: Response) -> bool:
    if response.request.method != "POST":
        return False
    if re.search(r"/api/sessions/.+/messages", response.url) is None:
        return False
    if response.status != 200:
        return False
    body = response.request.post_data_json
    return isinstance(body, dict) and "message" in body and "assistant_message_id" in body


def _expect_persisted_stream_after(page: Page, action: Callable[[], None]) -> Response:
    with page.expect_response(
        lambda response: (
            response.request.method == "POST" and re.search(r"/api/sessions/.+/messages", response.url) is not None
        ),
        timeout=20_000,
    ) as response_info:
        action()
    response = response_info.value
    assert _is_persisted_stream_response(response), (
        f"persisted stream failed: {response.status} {response.url} body={response.request.post_data_json}"
    )
    return response


def _save_failure_once(page: Page) -> dict[str, Any]:
    state: dict[str, Any] = {"attempts": 0, "failed_body": None, "retry_body": None}

    def handler(route: Route) -> None:
        if route.request.method != "POST":
            route.continue_()
            return
        state["attempts"] += 1
        if state["attempts"] == 1:
            state["failed_body"] = route.request.post_data_json
            route.fulfill(
                status=503,
                content_type="application/json",
                body='{"detail":"e2e injected save failure"}',
            )
            return
        state["retry_body"] = route.request.post_data_json
        route.continue_()

    page.route("**/api/sessions", handler)
    return state


@pytest.mark.e2e
def test_stop_persists_partial_after_reload(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    """Stopping a persisted stream leaves the partial assistant message after reload."""
    provider = configured_e2e_openai_provider
    first_prompt = "pr17 seed persisted session"
    stop_prompt = "pr17 stop persisted stream"
    partial = "partial answer before stop"
    provider.set_script(first_prompt, ["seed answer"])
    stop_gate = script_gate
    provider.set_script(stop_prompt, [partial, stop_gate, " should not be needed"])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, first_prompt)
    session_id = _wait_for_saved_session(page)
    expect(_message_list(page).get_by_text("seed answer")).to_be_visible(timeout=20_000)

    _send(page, stop_prompt)
    expect(_message_list(page).get_by_text(partial)).to_be_visible(timeout=20_000)
    with page.expect_response(
        lambda response: (
            response.request.method == "POST" and re.search(r"/messages/.+/stop$", response.url) is not None
        ),
        timeout=10_000,
    ) as stop_response_info:
        page.locator('button[title="Stop"]').click()
    stop_response = stop_response_info.value
    assert stop_response.ok, f"stop API failed: {stop_response.status} {stop_response.text()}"
    body = stop_response.json()
    assert body["status"] == "terminal-complete"
    assert body["terminal_result"]["partial"] is True
    stop_gate.release()  # stop observed; let the mock handler exit (tail write is dropped)
    expect(page.get_by_test_id("chat-send-button")).to_be_visible(timeout=20_000)

    page.reload()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{session_id}(?:\\?.*)?$"))
    expect(_message_list(page).get_by_text(partial)).to_be_visible(timeout=20_000)
    expect(_message_list(page).get_by_text(stop_prompt)).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_stop_button_click_awaits_stop_api_persisted_response(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    """Send only reappears after the stop/finalize API confirms the partial committed.

    Regression: previously Send reappeared as soon as the local fetch closed,
    independent of whether the backend had actually persisted the aborted partial.
    This asserts the explicit stop/finalize API contract directly, rather than only
    observing the visible effect (partial present after reload).
    """
    provider = configured_e2e_openai_provider
    first_prompt = "pr18 seed persisted session"
    stop_prompt = "pr18 stop api contract"
    partial = "pr18 partial before stop"
    provider.set_script(first_prompt, ["seed answer"])
    stop_gate = script_gate
    provider.set_script(stop_prompt, [partial, stop_gate, " should not be needed"])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, first_prompt)
    _wait_for_saved_session(page)
    expect(_message_list(page).get_by_text("seed answer")).to_be_visible(timeout=20_000)

    _send(page, stop_prompt)
    expect(_message_list(page).get_by_text(partial)).to_be_visible(timeout=20_000)

    held_stop_route: Route | None = None

    def hold_stop_response(route: Route) -> None:
        nonlocal held_stop_route
        if route.request.method == "POST" and re.search(r"/messages/.+/stop$", route.request.url) is not None:
            held_stop_route = route
            return
        route.continue_()

    def is_stop_response(response: Response) -> bool:
        return response.request.method == "POST" and re.search(r"/messages/.+/stop$", response.url) is not None

    stop_response: Response | None = None
    page.route("**/messages/*/stop", hold_stop_response)
    try:
        page.locator('button[title="Stop"]').click()
        assert held_stop_route is not None, "Stop API request was not intercepted"
        # Send must not be visible while the stop/finalize request is still in flight,
        # even though the local stream fetch may already be winding down.
        expect(page.get_by_test_id("chat-send-button")).not_to_be_visible()

        with page.expect_response(is_stop_response, timeout=10_000) as stop_response_info:
            held_stop_route.continue_()
        held_stop_route = None
        stop_response = stop_response_info.value
    finally:
        if held_stop_route is not None:
            try:
                held_stop_route.continue_()
            except Exception:
                pass
        page.unroute("**/messages/*/stop", hold_stop_response)

    assert stop_response is not None, "Stop API response was not received"
    assert stop_response.ok, f"stop API failed: {stop_response.status} {stop_response.text()}"
    body = stop_response.json()
    assert body["status"] == "terminal-complete"
    assert body["terminal_result"]["partial"] is True
    assert body["selected_message_id"] is not None
    assert body["revision"] >= 1
    stop_gate.release()  # stop observed; let the mock handler exit (tail write is dropped)

    expect(page.get_by_test_id("chat-send-button")).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_dirty_save_retry_preserves_snapshot_and_saves_after_retry(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A failed first auto-save exposes Retry and retries the same save snapshot."""
    provider = configured_e2e_openai_provider
    prompt = "pr17 dirty retry prompt"
    answer = "dirty retry answer"
    provider.set_script(prompt, [answer])
    save_state = _save_failure_once(page)

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, prompt)

    expect(_message_list(page).get_by_text(answer)).to_be_visible(timeout=20_000)
    expect(page.get_by_role("main").get_by_text("Couldn't save changes.")).to_be_visible(timeout=20_000)
    page.get_by_role("button", name="Retry").click()
    _wait_for_saved_session(page)
    _wait_for_saved_indicator(page)

    assert save_state["attempts"] >= 2
    assert save_state["failed_body"] == save_state["retry_body"]


@pytest.mark.e2e
def test_dirty_save_state_survives_same_boundary_reload_guard(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A same-boundary history sync does not erase local messages with a dirty save job."""
    provider = configured_e2e_openai_provider
    prompt = "pr17 dirty reload guard prompt"
    answer = "dirty reload guard answer"
    provider.set_script(prompt, [answer])
    _save_failure_once(page)

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, prompt)

    expect(_message_list(page).get_by_text(answer)).to_be_visible(timeout=20_000)
    expect(page.get_by_role("main").get_by_text("Couldn't save changes.")).to_be_visible(timeout=20_000)

    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.evaluate("window.dispatchEvent(new PopStateEvent('popstate'))")
    expect(_message_list(page).get_by_text(answer)).to_be_visible(timeout=20_000)
    expect(_message_list(page).get_by_text(prompt)).to_be_visible(timeout=20_000)
    expect(page.get_by_role("main").get_by_text("Couldn't save changes.")).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_edit_save_and_submit_keeps_canonical_branch_visible(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Editing a saved user message and submitting keeps the canonical branch visible."""
    provider = configured_e2e_openai_provider
    original_prompt = "z08 edit submit original prompt"
    original_answer = "z08 edit submit original answer"
    edited_prompt = "z08 edit submit edited prompt"
    edited_answer = "z08 edit submit edited answer"
    provider.set_script(original_prompt, [original_answer])
    provider.set_script(edited_prompt, [edited_answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, original_prompt)
    session_id = _wait_for_saved_session(page)
    expect(_message_list(page).get_by_text(original_answer)).to_be_visible(timeout=20_000)

    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(original_prompt, exact=True)).first
    expect(message_item).to_be_visible(timeout=5_000)
    message_item.hover()
    message_item.get_by_role("button", name="Actions").click(timeout=5_000)
    page.get_by_role("menuitem", name="Edit").click(timeout=5_000)

    editor = page.locator("fieldset").filter(has=page.get_by_role("textbox", name="Edit"))
    edit_textbox = editor.get_by_role("textbox", name="Edit")
    expect(edit_textbox).to_be_visible(timeout=5_000)
    edit_textbox.fill(edited_prompt)
    _expect_persisted_stream_after(page, lambda: editor.get_by_role("button", name="Resend").click())

    expect(_message_list(page).get_by_text(edited_prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(_message_list(page).get_by_text(edited_answer, exact=True)).to_be_visible(timeout=20_000)

    page.reload()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{session_id}(?:\\?.*)?$"))
    expect(_message_list(page).get_by_text(edited_prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(_message_list(page).get_by_text(edited_answer, exact=True)).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_resend_user_message_keeps_canonical_branch_visible(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Resending a saved user message keeps the canonical resend branch visible."""
    provider = configured_e2e_openai_provider
    prompt = "z08 resend canonical branch prompt"
    answer = "z08 resend canonical branch answer"
    provider.set_script(prompt, [answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, prompt)
    session_id = _wait_for_saved_session(page)
    expect(_message_list(page).get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)

    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(prompt, exact=True)).first
    expect(message_item).to_be_visible(timeout=5_000)
    message_item.evaluate("element => element.scrollIntoView({ block: 'center', inline: 'nearest' })")
    wait_for_stable_top(message_item)
    message_item.hover()
    resend_button = message_item.get_by_role("button", name="Resend")
    expect(resend_button).to_have_css("opacity", "1", timeout=5_000)
    expect(resend_button).to_have_css("pointer-events", "auto", timeout=5_000)
    _expect_persisted_stream_after(page, lambda: resend_button.click(timeout=5_000))

    expect(_message_list(page).get_by_text(prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(_message_list(page).get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)

    page.reload()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{session_id}(?:\\?.*)?$"))
    expect(_message_list(page).get_by_text(prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(_message_list(page).get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
