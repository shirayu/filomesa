"""E2E regressions for structured output request delivery and visible JSON responses."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.chat.persistence_helpers import (
    goto_chat,
    message_list,
    wait_for_saved_indicator,
    wait_for_saved_session,
)
from tests.e2e.openai_mock_provider import E2EOpenAIProvider
from tests.factories import validate_json_object


@pytest.mark.e2e
def test_json_schema_reaches_provider_before_and_after_initial_save(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """The upstream dummy only returns JSON when it receives the expected schema."""
    "normal-send-terminal-saved-visible"
    "structured-output-session-promotion"
    provider = configured_e2e_openai_provider
    first_prompt = "structured output initial chat send"
    second_prompt = "structured output send after autosave"
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "response",
            "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
        },
    }
    provider.set_response_format_script(response_format, ['{"ok": true}'])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    goto_chat(page, frontend_url, provider)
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
    expect(message_list(page)).to_contain_text('"ok": true', timeout=20_000)
    expect(message_list(page).get_by_test_id("structured-output-toggle")).to_have_count(1, timeout=20_000)

    session_id = wait_for_saved_session(page)
    wait_for_saved_indicator(page)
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
    second_body = validate_json_object(second_response.request.post_data_json)
    params = validate_json_object(second_body.get("params"))
    assert params.get("response_format") == response_format
    expect(message_list(page).get_by_text(second_prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(message_list(page).get_by_test_id("structured-output-toggle")).to_have_count(2, timeout=20_000)
    wait_for_saved_indicator(page)

    page.get_by_role("link", name="New Chat", exact=True).click()
    expect(page).to_have_url(re.compile(r".*/chat(?:\?.*)?$"))
    page.get_by_test_id("generation-parameter-popover-trigger").click()
    expect(
        page.get_by_test_id("structured-output-section").get_by_role("radio", name="JSON Schema")
    ).not_to_be_checked()
