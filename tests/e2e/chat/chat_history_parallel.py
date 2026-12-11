"""Controlled two-worker chat-history mutation coverage."""

from __future__ import annotations

from typing import Any, cast
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Page, Response, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user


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


def run_chat_history_search_pagination_contract(
    *, page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> int:
    """Run the exact-count mutation contract owned by one xdist worker account."""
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
    with page.expect_response(
        lambda response: _is_session_list_response(response, page=1, limit=10, sort="last_activity_desc")
    ) as history_page_info:
        page.get_by_test_id("history-pagination").get_by_role("button", name="Next page").first.click()
    assert history_page_info.value.json()["page"] == 1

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
    expect(page.get_by_test_id("global-search-chat-results")).to_be_visible()

    with page.expect_response(
        lambda response: _is_message_search_response(response, query="needle", offset=20)
    ) as content_page_info:
        page.get_by_role("button", name="Load more").click()
    content_page_body = content_page_info.value.json()
    assert content_page_body["offset"] == 20
    assert content_page_body["limit"] == 20
    final_total_count = content_page_body["total_count"]
    assert final_total_count == 21
    return final_total_count
