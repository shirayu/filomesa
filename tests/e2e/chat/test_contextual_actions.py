"""Contextual message and session action acceptance E2E coverage."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.chat.test_stream_backed_acceptance import (
    create_saved_session,
    expect_visible,
    goto_saved_chat,
    send_message,
)
from tests.e2e.interaction_helpers import wait_for_opacity, wait_for_stable_top
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

pytestmark = pytest.mark.e2e_browser_oracle


@pytest.mark.e2e
def test_fine_pointer_contextual_actions_reveal_without_geometry_shift(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Fine-pointer actions reveal on hover or focus without moving the message."""
    provider = configured_e2e_openai_provider
    prompt = "contextual action geometry prompt"
    answer = "contextual action geometry answer"
    provider.set_script(prompt, [answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "contextual-action fine pointer")
    goto_saved_chat(page, frontend_url, session_id, provider)
    send_message(page, prompt)
    expect_visible(page.get_by_text(answer, exact=True), "assistant message")

    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(answer, exact=True)).first
    expect_visible(message_item, "message item")
    action = message_item.locator("[data-message-action-region] .contextual-action").first
    wait_for_opacity(action, "0")
    message_item.evaluate("element => element.scrollIntoView({ block: 'center', inline: 'nearest' })")
    wait_for_stable_top(message_item)
    before_box = message_item.bounding_box()
    assert before_box is not None

    page.mouse.move(before_box["x"] + before_box["width"] / 2, before_box["y"] + before_box["height"] / 2)
    wait_for_opacity(action, "1")
    after_hover_box = message_item.bounding_box()
    assert after_hover_box is not None
    for key in ("x", "y", "width", "height"):
        assert abs(after_hover_box[key] - before_box[key]) <= 1

    page.evaluate("document.activeElement?.blur()")
    page.mouse.move(1, 1)
    wait_for_opacity(action, "0")
    action.focus()
    expect(action).to_be_focused()
    wait_for_opacity(action, "1")
