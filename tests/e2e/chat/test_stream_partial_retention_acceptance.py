"""Production E2E coverage for recoverable partial stream output."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.chat.test_stream_backed_acceptance import (
    composer,
    create_saved_session,
    ensure_model_selected,
    expect_visible,
    goto_saved_chat,
    stream_response_start_after,
)
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptDisconnect


@pytest.mark.e2e
@pytest.mark.parametrize("is_saved_session", [True, False], ids=["saved", "tempchat"])
def test_stream_backed_acceptance_error_keeps_partial_copyable(
    is_saved_session: bool,
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    "stream-error-retains-partial-for-copy"
    provider = configured_e2e_openai_provider
    prompt = "t05 stream error partial prompt"
    partial_answer = "t05 received partial answer"
    provider.set_script(prompt, [partial_answer, ScriptDisconnect()])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    if is_saved_session:
        session_id = create_saved_session(page, frontend_url, "stream error partial retention acceptance")
        goto_saved_chat(page, frontend_url, session_id, provider)
        stream_url_pattern = r"/api/sessions/.+/messages$"
    else:
        page.goto(f"{frontend_url}/chat?temp=true&model={provider.wire_model_id}")
        ensure_model_selected(page, provider.wire_model_id)
        stream_url_pattern = r"/api/chat/completions$"

    composer(page).fill(prompt)
    send_button = expect_visible(page.get_by_test_id("chat-send-button"), "send button")
    expect(send_button).to_be_enabled(timeout=20_000)
    stream_response_start_after(page, lambda: send_button.click(), stream_url_pattern)
    viewport = page.get_by_test_id("message-list-viewport")
    expect_visible(viewport.get_by_text(prompt, exact=True), "sent user message")
    expect_visible(viewport.get_by_text(partial_answer, exact=True), "retained partial answer")
    message_item = viewport.locator("[data-message-id]").filter(has_text=partial_answer).first
    copy_action = expect_visible(
        message_item.get_by_test_id("message-copy-action").get_by_role("button", name="Copy message", exact=True),
        "copy action",
    )
    expect(copy_action).to_be_enabled()
    expect_visible(page.get_by_test_id("chat-send-button"), "non-streaming send control")
    if is_saved_session:
        page.reload()
        expect_visible(viewport.get_by_text(prompt, exact=True), "sent user message after reload")
        expect_visible(viewport.get_by_text(partial_answer, exact=True), "persisted partial answer after reload")
        expect(copy_action).to_be_enabled()
    else:
        assert "temp=true" in page.url
    expect(page.get_by_test_id("remote-change-indicator")).not_to_be_attached()
    page.evaluate(
        """() => {
            window.retainedPartialCopies = [];
            Object.defineProperty(navigator, 'clipboard', {
                configurable: true,
                value: { writeText: async text => { window.retainedPartialCopies.push(text); } },
            });
        }"""
    )
    copy_action.press("Enter")
    assert page.evaluate("window.retainedPartialCopies") == [partial_answer]


@pytest.mark.e2e
def test_failure_without_output_stays_and_the_next_send_succeeds(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    provider = configured_e2e_openai_provider
    failing_prompt = "t05 failure without output prompt"
    next_prompt = "t05 prompt after the empty failure"
    next_answer = "t05 answer after the empty failure"
    provider.set_script(failing_prompt, [ScriptDisconnect()])
    provider.set_script(next_prompt, [next_answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "empty failure retention acceptance")
    goto_saved_chat(page, frontend_url, session_id, provider)
    messages = page.get_by_test_id("message-list-viewport").locator("[data-message-id]")
    initial_count = messages.count()
    send_button = expect_visible(page.get_by_test_id("chat-send-button"), "send button")

    composer(page).fill(failing_prompt)
    expect(send_button).to_be_enabled(timeout=20_000)
    stream_response_start_after(page, lambda: send_button.click(), r"/api/sessions/.+/messages$")
    expect_visible(page.get_by_test_id("chat-send-button"), "non-streaming send control")
    expect(messages).to_have_count(initial_count + 2)
    failed_answer = messages.last
    expect_visible(failed_answer.get_by_test_id("generation-outcome-badge"), "failed answer badge")
    expect_visible(failed_answer.get_by_role("button", name="Retry", exact=True), "failed answer retry")

    composer(page).fill(next_prompt)
    expect(send_button).to_be_enabled(timeout=20_000)
    stream_response_start_after(page, lambda: send_button.click(), r"/api/sessions/.+/messages$")
    expect_visible(messages.get_by_text(next_answer, exact=True), "answer after the empty failure")
    expect(messages).to_have_count(initial_count + 4)
    expect(page.get_by_test_id("remote-change-indicator")).not_to_be_attached()
    page.reload()
    expect(messages).to_have_count(initial_count + 4)
    expect(messages.get_by_test_id("generation-outcome-badge")).to_have_count(1)


@pytest.mark.e2e
def test_first_turn_failure_without_output_is_saved_with_the_new_session(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    provider = configured_e2e_openai_provider
    prompt = "t05 first turn failure prompt"
    provider.set_script(prompt, [ScriptDisconnect()])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(page, provider.wire_model_id)
    composer(page).fill(prompt)
    send_button = expect_visible(page.get_by_test_id("chat-send-button"), "send button")
    expect(send_button).to_be_enabled(timeout=20_000)
    stream_response_start_after(page, lambda: send_button.click(), r"/api/chat/completions$")

    expect(page).to_have_url(re.compile(r"/chat/[0-9a-f-]{36}"), timeout=20_000)
    messages = page.get_by_test_id("message-list-viewport").locator("[data-message-id]")
    expect(messages).to_have_count(2)
    page.reload()
    expect(messages).to_have_count(2)
    expect_visible(messages.last.get_by_test_id("generation-outcome-badge"), "saved first-turn failure badge")

    expect_visible(page.get_by_test_id("session-info-trigger"), "session information trigger").click()
    expect(page.get_by_test_id("session-info-failure-count")).to_have_text("1")
    expect(page.get_by_test_id("session-info-content")).to_contain_text("Reported by the browser or an import")
