"""Shared browser helpers for chat persistence journeys."""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

from tests.e2e.openai_mock_provider import E2EOpenAIProvider

SESSION_URL_RE = re.compile(r"/chat/[0-9a-f-]{36}(?:\?.*)?$")


def goto_chat(page: Page, frontend_url: str, provider: E2EOpenAIProvider) -> None:
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=10_000)


def message_list(page: Page):
    """Scope message text assertions to the message list so sidebar previews cannot match instead."""
    return page.get_by_test_id("message-list-viewport")


def wait_for_saved_session(page: Page) -> str:
    expect(page).to_have_url(SESSION_URL_RE, timeout=20_000)
    return page.url.rsplit("/", 1)[-1]


def wait_for_saved_indicator(page: Page) -> None:
    expect(page.get_by_text("Saved messages")).to_be_visible(timeout=20_000)
