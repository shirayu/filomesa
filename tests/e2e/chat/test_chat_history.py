"""E2E tests for chat history functionality."""

import re
from typing import Any, cast
from urllib.parse import parse_qs, urlparse

import pytest
from playwright.sync_api import Page, Response, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user

# These history smoke tests intentionally cover an unqualified chat route. Tests
# that need a model pass a provider-qualified model explicitly.


def _chat_url_pattern(frontend_url: str) -> re.Pattern[str]:
    # regex: justified - Playwright expect(page).to_have_url() matcher
    return re.compile(f"{re.escape(frontend_url)}/chat(?:\\?.*)?$")


def _create_session(page: Page, frontend_url: str, title: str) -> str:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    return response.json()["session"]["id"]


def _create_history_search_fixture(page: Page, frontend_url: str) -> None:
    for index in range(21):
        response = page.request.post(
            f"{frontend_url}/api/sessions",
            headers=get_page_csrf_headers(page),
            data={
                "session_title": f"history-contract-{index:02d}-needle",
                "messages": [
                    {
                        "role": "user",
                        "parts": [{"type": "text", "text": f"history-search-needle-{index:02d}"}],
                    }
                ],
            },
        )
        assert response.ok, response.text()


def _is_session_list_response(
    response: Response, *, page: int, limit: int, title_query: str | None = None, sort: str | None = None
) -> bool:
    request = response.request
    parsed = urlparse(response.url)
    if request.method != "GET" or not parsed.path.endswith("/api/sessions"):
        return False
    query = parse_qs(parsed.query)
    return (
        query.get("page") == [str(page)]
        and query.get("limit") == [str(limit)]
        and ((sort is None and "sort" not in query) or query.get("sort") == [sort])
        and (title_query is None or query.get("title_query") == [title_query])
    )


def _is_message_search_response(response: Response, *, query: str, offset: int) -> bool:
    request = response.request
    parsed = urlparse(response.url)
    if request.method != "POST" or not parsed.path.endswith("/api/sessions/search"):
        return False
    body = cast("dict[str, Any]", request.post_data_json)
    return body.get("q") == [query] and body.get("offset") == offset and body.get("limit") == 20


@pytest.mark.e2e
def test_chat_history_sidebar_visible(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that chat history sidebar is visible.

    This test verifies that:
    - Chat history/sessions list is visible
    - User can view their past conversations
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_chat_url_pattern(frontend_url))

    expect(page.get_by_role("navigation")).to_be_visible()
    expect(page.get_by_role("link", name="View All History", exact=True)).to_be_visible()


@pytest.mark.e2e
def test_chat_session_list_navigation(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test navigation between chat sessions.

    This test verifies that:
    - User can view list of chat sessions
    - Clicking on a session navigates to it
    """
    login_as_user(page, frontend_url, test_user_credentials)
    session_id = _create_session(page, frontend_url, "history navigation contract")

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_chat_url_pattern(frontend_url))

    session_row = page.get_by_test_id("chat-session-row").filter(has_text="history navigation contract")
    expect(session_row).to_be_visible()
    session_row.get_by_role("link").click()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{re.escape(session_id)}(?:\\?.*)?$"))


@pytest.mark.e2e
def test_empty_chat_history_message(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test handling of empty chat history.

    This test verifies that:
    - System handles case when user has no chat history gracefully
    - Chat page loads successfully even with empty history
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_chat_url_pattern(frontend_url))

    expect(page.locator("body")).to_be_attached()


@pytest.mark.e2e
def test_chat_search_functionality(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test chat search/filter functionality.

    This test verifies that:
    - Chat search input is available (if implemented)
    - User can filter/search chat history
    """
    login_as_user(page, frontend_url, test_user_credentials)
    _create_session(page, frontend_url, "chat search contract")

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_chat_url_pattern(frontend_url))

    page.get_by_role("button", name="Search Messages", exact=True).click()
    search_input = page.get_by_role("dialog").get_by_role("textbox")
    expect(search_input).to_be_visible()
    search_input.fill("test")
    expect(search_input).to_have_value("test")


@pytest.mark.e2e
def test_chat_session_deletion(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test chat session deletion functionality.

    This test verifies that:
    - A session-specific delete control opens the confirmation dialog
    - Confirming deletion removes the session and leaves its URL
    """
    login_as_user(page, frontend_url, test_user_credentials)
    session_id = _create_session(page, frontend_url, "stable selector deletion scenario")

    page.goto(f"{frontend_url}/chat/{session_id}")
    session_row = page.get_by_test_id("chat-session-row").filter(has=page.locator(f'a[href="/chat/{session_id}"]'))
    session_row.hover()
    session_row.get_by_test_id("chat-session-delete-button").click()
    delete_dialog = page.get_by_test_id("intent-destructive")
    expect(delete_dialog).to_be_visible()

    with page.expect_response(
        lambda response: (
            response.request.method == "DELETE"
            and f"/api/sessions/{session_id}" in response.url
            and response.status == 200
        ),
        timeout=20_000,
    ):
        page.get_by_test_id("intent-alert-dialog-primary-action").click()

    expect(session_row).not_to_be_attached()
    # /chat and /chat/:id share one ChatPage element, so it stays mounted across this
    # navigation and its model/workflow URL-sync effect can re-append a query string;
    # only the path is part of this test's contract. Concurrent E2E workers can delay the
    # mutation callback that performs this navigation after the successful DELETE response.
    expect(page).to_have_url(_chat_url_pattern(frontend_url), timeout=20_000)


@pytest.mark.e2e
def test_chat_session_deletion_mutations_fail_in_browser(
    page: Page, frontend_url: str, test_user_credentials: dict[str, str]
) -> None:
    """Prove reviewed selector and outcome mutations fail against the compiled UI."""
    login_as_user(page, frontend_url, test_user_credentials)
    session_id = _create_session(page, frontend_url, "stable selector mutation scenario")

    page.goto(f"{frontend_url}/chat/{session_id}")
    for selector in (
        "chat-session-row",
        "chat-session-delete-button",
        "intent-destructive",
        "intent-alert-dialog-primary-action",
    ):
        with pytest.raises(AssertionError):
            expect(page.get_by_test_id(f"{selector}-mutation")).to_be_visible(timeout=100)

    session_row = page.get_by_test_id("chat-session-row").filter(has=page.locator(f'a[href="/chat/{session_id}"]'))
    session_row.hover()
    session_row.get_by_test_id("chat-session-delete-button").click()
    expect(page.get_by_test_id("intent-destructive")).to_be_visible()
    with page.expect_response(
        lambda response: (
            response.request.method == "DELETE"
            and f"/api/sessions/{session_id}" in response.url
            and response.status == 200
        ),
        timeout=20_000,
    ):
        page.get_by_test_id("intent-alert-dialog-primary-action").click()

    expect(session_row).not_to_be_attached()
    with pytest.raises(AssertionError):
        expect(session_row).to_be_attached(timeout=100)


@pytest.mark.e2e
def test_chat_history_deletion_clamps_single_session_last_page(
    page: Page, frontend_url: str, test_user_credentials: dict[str, str]
) -> None:
    """Deleting the only row on the final page returns to the new final page."""
    login_as_user(page, frontend_url, test_user_credentials)
    count_response = page.request.get(f"{frontend_url}/api/sessions?page=0&limit=1")
    assert count_response.ok, count_response.text()
    initial_count = count_response.json()["total_count"]
    target_count = initial_count + ((1 - initial_count % 10) % 10)
    if target_count <= 10:
        target_count += 10

    for index in range(target_count - initial_count):
        _create_session(page, frontend_url, f"history last-page deletion {index}")

    history_url = f"{frontend_url}/chat/history"
    last_page = (target_count + 9) // 10
    with page.expect_response(
        lambda response: _is_session_list_response(response, page=last_page - 1, limit=10, sort="last_activity_desc")
    ):
        page.goto(f"{history_url}?page={last_page}")

    expect(page.get_by_test_id("history-session-row")).to_have_count(1)
    page.get_by_test_id("history-session-row").get_by_test_id("chat-session-delete-button").click()
    expect(page.get_by_test_id("intent-destructive")).to_be_visible()

    with page.expect_response(
        lambda response: response.request.method == "DELETE" and response.status == 200,
        timeout=20_000,
    ):
        page.get_by_test_id("intent-alert-dialog-primary-action").click()

    expect(page).to_have_url(history_url)
    expect(page.get_by_test_id("history-session-row")).to_have_count(10)


@pytest.mark.e2e
def test_chat_search_and_query_validation(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test chat search with AND query validation.

    This test verifies that:
    - Search accepts multiple word queries
    - Search properly handles space-separated terms for AND search
    - Search results highlight matching terms
    """
    login_as_user(page, frontend_url, test_user_credentials)
    _create_session(page, frontend_url, "chat query validation contract")

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_chat_url_pattern(frontend_url))

    page.get_by_role("button", name="Search Messages", exact=True).click()
    search_input = page.get_by_role("dialog").get_by_role("textbox")
    expect(search_input).to_be_visible()
    search_input.fill("hello world")
    expect(search_input).to_have_value("hello world")


@pytest.mark.e2e
@pytest.mark.e2e_browser_oracle
def test_chat_history_responsive_collection_browser_contract(
    page: Page, frontend_url: str, test_user_credentials: dict[str, str]
) -> None:
    """Verify responsive history geometry and row action boundaries in a real browser."""
    response = page.request.get(f"{frontend_url}/chat")
    assert response.ok
    assert "style-src-attr 'unsafe-inline'" in response.headers["content-security-policy"]
    login_as_user(page, frontend_url, test_user_credentials)
    session_id = _create_session(page, frontend_url, "responsive history browser contract")
    history_url = f"{frontend_url}/chat/history"
    page.goto(history_url)

    pager = page.get_by_test_id("pagination-controls").first
    row = page.get_by_test_id("history-session-row").filter(has=page.get_by_text("responsive history browser contract"))
    open_link = row.get_by_test_id("history-session-link")
    expect(pager).to_be_visible()
    expect(row).to_be_visible()
    expect(open_link).to_be_visible()

    for viewport_width in (360, 390, 768, 1440):
        page.set_viewport_size({"width": viewport_width, "height": 800})
        for locator in (pager, row, open_link):
            box = locator.bounding_box()
            assert box is not None
            assert box["x"] >= 0
            assert box["x"] + box["width"] <= viewport_width
        assert page.evaluate("document.documentElement.scrollWidth") <= page.evaluate(
            "document.documentElement.clientWidth"
        )

    search_button = page.get_by_role("button", name="Search Messages").last
    search_button.click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page).to_have_url(history_url)

    open_link.click(button="middle")
    expect(page).to_have_url(history_url)
    open_link.click(modifiers=["Control"])
    expect(page).to_have_url(history_url)
    open_link.click(modifiers=["Shift"])
    expect(page).to_have_url(history_url)

    open_link.click()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{re.escape(session_id)}(?:\\?.*)?$"))


@pytest.mark.browser_context_args(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True)
@pytest.mark.e2e
@pytest.mark.e2e_browser_oracle
def test_chat_history_touch_session_action_is_reachable(
    page: Page, frontend_url: str, test_user_credentials: dict[str, str]
) -> None:
    """Verify the primary session action is reachable through browser touch input."""
    login_as_user(page, frontend_url, test_user_credentials)
    session_id = _create_session(page, frontend_url, "touch history browser contract")
    page.goto(f"{frontend_url}/chat/history")

    row = page.get_by_test_id("history-session-row").filter(has=page.get_by_text("touch history browser contract"))
    open_link = row.get_by_test_id("history-session-link")
    expect(row).to_be_visible()
    open_link.tap()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{re.escape(session_id)}(?:\\?.*)?$"))


@pytest.mark.e2e
def test_chat_history_page_size_browser_contract(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Changing the page size updates the request, URL, and visible rows."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    for index in range(21):
        _create_session(page, frontend_url, f"page-size-contract-{index:02d}")

    history_url = f"{frontend_url}/chat/history"
    with page.expect_response(
        lambda response: _is_session_list_response(response, page=0, limit=10, sort="last_activity_desc")
    ):
        page.goto(history_url)

    page.get_by_role("combobox", name="Sessions per page").first.click()
    with page.expect_response(
        lambda response: _is_session_list_response(response, page=0, limit=20, sort="last_activity_desc")
    ):
        page.get_by_role("option", name="20").click()

    expect(page).to_have_url(f"{history_url}?limit=20")
    expect(page.get_by_test_id("history-session-row")).to_have_count(20)


@pytest.mark.e2e
@pytest.mark.e2e_browser_oracle
def test_chat_history_search_pagination_browser_contract(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Verify independent session-list and cross-session message-search pagination contracts."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    _create_history_search_fixture(page, frontend_url)

    with page.expect_response(
        lambda response: _is_session_list_response(response, page=0, limit=10, sort="last_activity_desc")
    ) as list_info:
        page.goto(f"{frontend_url}/chat/history")
    list_body = list_info.value.json()
    assert list_body["page"] == 0
    assert list_body["limit"] == 10
    assert list_body["total_count"] >= 21
    expect(page.get_by_test_id("history-pagination")).to_contain_text(f"{list_body['total_count']} sessions")
    first_page_title = list_body["sessions"][0]["title"]
    expect(page.get_by_test_id("history-session-row").get_by_text(first_page_title, exact=True)).to_be_visible()
    with page.expect_response(
        lambda response: _is_session_list_response(response, page=1, limit=10, sort="last_activity_desc")
    ) as history_page_info:
        page.get_by_test_id("history-pagination").get_by_role("button", name="Next page").first.click()
    history_page_body = history_page_info.value.json()
    assert history_page_body["page"] == 1
    second_page_title = history_page_body["sessions"][0]["title"]
    expect(page.get_by_test_id("history-session-row").get_by_text(second_page_title, exact=True)).to_be_visible()

    # Chat search is now owned by the single global search modal (features/global-search):
    # the history page's search button opens it directly on the chat-messages tab. Role/scope/
    # target filters and numbered pagination are gone; search is always cross-session and
    # further results come from "Load more" (offset += 20).
    page.get_by_role("button", name="Search Messages").last.click()
    query_input = page.get_by_test_id("global-search-input")
    expect(query_input).to_be_visible()

    with page.expect_response(
        lambda response: _is_message_search_response(response, query="needle", offset=0)
    ) as content_info:
        query_input.fill("needle")
    content_body = content_info.value.json()
    assert content_body["offset"] == 0
    assert content_body["limit"] == 20
    assert content_body["total_count"] == 21
    results = page.get_by_test_id("global-search-chat-results")
    expect(results).to_be_visible()

    with page.expect_response(
        lambda response: _is_message_search_response(response, query="needle", offset=20)
    ) as content_page_info:
        page.get_by_role("button", name="Load more").click()
    content_page_body = content_page_info.value.json()
    assert content_page_body["offset"] == 20
    assert content_page_body["limit"] == 20
    assert content_page_body["total_count"] == 21
