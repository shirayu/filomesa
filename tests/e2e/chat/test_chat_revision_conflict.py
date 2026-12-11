"""E2E API checks for chat revision conflict behavior."""

import pytest
from playwright.sync_api import Page

from tests.e2e.auth_helpers import get_page_csrf_headers, login_fresh_as_user


def _create_session(page: Page, frontend_url: str, title: str) -> tuple[str, int]:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    session = response.json()["session"]
    return session["id"], session["revision"]


@pytest.mark.e2e
def test_stale_chat_revision_is_rejected_without_overwriting_newer_change(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    """Backend revision conflict is the source of truth for stale persisted mutations."""
    login_fresh_as_user(page, frontend_url, test_user_credentials)
    session_id, observed_revision = _create_session(page, frontend_url, "Stale revision initial title")

    first_response = page.request.patch(
        f"{frontend_url}/api/sessions/{session_id}",
        headers=get_page_csrf_headers(page),
        data={"title": "First accepted title", "expected_revision": observed_revision},
    )
    assert first_response.ok, first_response.text()

    stale_response = page.request.patch(
        f"{frontend_url}/api/sessions/{session_id}",
        headers=get_page_csrf_headers(page),
        data={"title": "Stale overwrite attempt", "expected_revision": observed_revision},
    )
    assert stale_response.status == 409
    assert stale_response.json()["error_code"] == "error.chat.sessionRevisionConflict"
