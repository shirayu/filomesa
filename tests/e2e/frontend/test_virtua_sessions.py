"""Browser acceptance for the sidebar chat session virtual list task."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from playwright.sync_api import Page, expect

from filomesa.domain.value_objects.identifiers import SessionId
from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.e2e.frontend.virtua_fixtures import (
    CHAT_SESSION_FIXTURE_ITEM_COUNT,
    chat_session_fixture_item,
    install_chat_session_fixture,
)

MOUNT_MAX = 80


@pytest.mark.e2e
def test_sidebar_session_contract(page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]) -> None:
    """Keep accumulated sidebar sessions virtualized with actions above row lifecycle."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    create_response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": "Virtua session 000", "messages": []},
    )
    assert create_response.ok, create_response.text()
    first_session_id: SessionId = UUID(create_response.json()["session"]["id"])
    install_chat_session_fixture(page, first_session_id)
    page.goto(f"{frontend_url}/chat")

    navigation_region = page.get_by_test_id("sidebar-navigation-region")
    session_region = page.get_by_test_id("sidebar-session-region")
    scroll_owner = session_region.get_by_test_id("virtua-session-scroll-owner")
    row_probe = session_region.get_by_test_id("virtua-session-row")
    expect(navigation_region).to_be_visible()
    expect(session_region).to_be_visible()
    expect(scroll_owner).to_be_visible()
    expect(scroll_owner).to_have_attribute("data-scroll-owner", "chat-sessions")
    expect(scroll_owner.locator("xpath=ancestor::nav")).to_have_count(0)
    assert session_region.locator("[data-scroll-owner]").count() == 1
    expect(row_probe.first).to_be_visible()
    initial_count = row_probe.count()
    assert 0 < initial_count <= MOUNT_MAX
    assert initial_count < CHAT_SESSION_FIXTURE_ITEM_COUNT

    for page_number in range(1, CHAT_SESSION_FIXTURE_ITEM_COUNT // 10):
        scroll_top_before_load_more = 0
        if page_number > 1:
            scroll_owner.hover()
            page.mouse.wheel(0, 2_000)
            page.wait_for_function(
                "el => el.scrollTop > 0",
                arg=scroll_owner.element_handle(),
            )
            scroll_top_before_load_more = scroll_owner.evaluate("element => element.scrollTop")
            assert scroll_top_before_load_more > 0
        with page.expect_response(
            lambda response, page_number=page_number: (
                response.request.method == "GET"
                and urlparse(response.url).path.endswith("/api/sessions")
                and parse_qs(urlparse(response.url).query).get("page") == [str(page_number)]
            )
        ):
            session_region.get_by_role("button", name="Show More", exact=True).click()
        expect(row_probe.first).to_be_visible()
        assert 0 < row_probe.count() <= MOUNT_MAX
        if page_number > 1:
            scroll_top_after_load_more = scroll_owner.evaluate("element => element.scrollTop")
            assert scroll_top_after_load_more >= scroll_top_before_load_more

    expect(session_region.get_by_role("button", name="Show More", exact=True)).not_to_be_visible()
    scroll_owner.hover()
    page.mouse.wheel(0, 40_000)
    last_session_id = chat_session_fixture_item(CHAT_SESSION_FIXTURE_ITEM_COUNT - 1)["id"]
    last_row = session_region.locator(f'[data-testid="virtua-session-row"][data-session-id="{last_session_id}"]')
    expect(last_row).to_be_visible()
    assert row_probe.count() <= MOUNT_MAX

    last_link = last_row.get_by_role("link")
    last_link.focus()
    expect(last_link).to_be_focused()
    current_url = page.url
    last_link.click(modifiers=["Control"])
    expect(page).to_have_url(current_url)

    page.goto(f"{frontend_url}/chat")
    first_row = session_region.get_by_test_id("chat-session-row").first
    first_row.get_by_role("link").click()
    expect(page).to_have_url(re.compile(f".*/chat/{first_session_id}$"))
    expect(first_row).to_have_class(re.compile(r"bg-primary"))

    first_row.get_by_test_id("chat-session-edit-title-button").click()
    title_editor = first_row.get_by_role("textbox")
    expect(title_editor).to_be_visible()
    title_editor.press("Escape")
    first_row.get_by_role("button", name="Actions", exact=True).click()
    expect(page.get_by_role("menuitem", name="Edit title", exact=True)).to_be_visible()
    page.keyboard.press("Escape")

    second_row = session_region.get_by_test_id("chat-session-row").nth(1)
    second_row.hover()
    second_row.get_by_test_id("chat-session-delete-button").click()
    expect(page.get_by_test_id("intent-destructive")).to_be_visible()
    page.get_by_role("button", name="Cancel", exact=True).click()
    expect(page.get_by_test_id("intent-destructive")).not_to_be_visible()
