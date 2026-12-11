"""Browser acceptance for the global chat search virtual list task."""

from __future__ import annotations

import re
from typing import Any, cast
from urllib.parse import urlparse

import pytest
from playwright.sync_api import Page, Response, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.e2e.frontend.virtua_fixtures import (
    GLOBAL_SEARCH_FIXTURE_ITEM_COUNT,
    install_global_search_fixture,
)

MOUNT_MAX = 80


def _create_session(page: Page, frontend_url: str, title: str) -> str:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    return response.json()["session"]["id"]


def _is_search_response(response: Response, *, query: str, offset: int) -> bool:
    request = response.request
    parsed = urlparse(response.url)
    if request.method != "POST" or not parsed.path.endswith("/api/sessions/search"):
        return False
    body = cast("dict[str, Any]", request.post_data_json)
    return body.get("q") == [query] and body.get("offset") == offset and body.get("limit") == 20


@pytest.mark.e2e
def test_global_search_virtual_list_contract(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Keep global search virtualized through pagination, reset, focus, and navigation."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = _create_session(page, frontend_url, "virtua global search contract")
    install_global_search_fixture(page, session_id)

    page.goto(f"{frontend_url}/chat")
    page.get_by_role("button", name="Search Messages", exact=True).click()
    query_input = page.get_by_test_id("global-search-input")

    with page.expect_response(lambda response: _is_search_response(response, query="needle", offset=0)) as first_info:
        query_input.fill("needle")
    first_body = first_info.value.json()
    assert first_body["total_count"] == GLOBAL_SEARCH_FIXTURE_ITEM_COUNT

    dialog = page.get_by_role("dialog")
    scroll_owner = page.get_by_test_id("global-search-chat-scroll-owner")
    row_probe = page.get_by_test_id("global-search-chat-result-row")
    expect(scroll_owner).to_be_visible()
    expect(scroll_owner).to_have_attribute("data-scroll-owner", "global-search-chat")
    assert scroll_owner.evaluate("element => getComputedStyle(element).overflowY") == "auto"
    expect(row_probe.first).to_be_visible()
    assert 0 < row_probe.count() <= MOUNT_MAX
    assert row_probe.count() < GLOBAL_SEARCH_FIXTURE_ITEM_COUNT
    owner_values = dialog.locator("[data-scroll-owner]").evaluate_all(
        "els => els.map(e => e.getAttribute('data-scroll-owner'))"
    )
    assert owner_values == ["global-search-chat"]

    first_row = row_probe.first
    first_row.focus()
    expect(first_row).to_be_focused()
    first_row.click(modifiers=["Control"])
    expect(query_input).to_be_visible()

    for offset in range(20, GLOBAL_SEARCH_FIXTURE_ITEM_COUNT, 20):
        with page.expect_response(
            lambda response, expected_offset=offset: _is_search_response(
                response, query="needle", offset=expected_offset
            )
        ) as page_info:
            page.get_by_role("button", name="Load more").click()
        page_body = page_info.value.json()
        assert page_body["offset"] == offset
        assert page_body["total_count"] == GLOBAL_SEARCH_FIXTURE_ITEM_COUNT
        expect(row_probe.first).to_be_visible()
        assert 0 < row_probe.count() <= MOUNT_MAX

    scroll_owner.hover()
    page.mouse.wheel(0, 40_000)
    last_row = page.locator(
        '[data-testid="global-search-chat-result-row"][data-result-key*="00000000-0000-4000-9300-000000000200"]'
    )
    expect(last_row).to_be_visible()
    last_row.focus()
    expect(last_row).to_be_focused()

    with page.expect_response(lambda response: _is_search_response(response, query="reset", offset=0)):
        query_input.fill("reset")
    reset_row = page.get_by_test_id("global-search-chat-result-row").first
    expect(reset_row).to_contain_text("virtua-search-reset-000")
    assert page.get_by_test_id("global-search-chat-result-row").count() <= MOUNT_MAX
    expect(page.get_by_text("virtua-search-needle-000", exact=True)).not_to_be_attached()

    reset_row.click()
    expect(page).to_have_url(re.compile(rf".*/chat/{re.escape(session_id)}\?messageId=.*"))
