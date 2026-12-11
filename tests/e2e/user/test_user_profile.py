"""E2E coverage for authenticated user sidebar identity."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user


@pytest.mark.e2e
def test_sidebar_displays_authenticated_username(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Verify the authenticated user's username is visible in the chat sidebar."""
    login_as_user(page, frontend_url, worker_test_user_credentials)

    page.goto(f"{frontend_url}/chat")
    page.wait_for_load_state("load")

    username = worker_test_user_credentials["username"]
    # The sidebar shows the username in a <p> element in the User Info section.
    # Wait explicitly for it to appear after auth state is loaded.
    expect(page.get_by_text(username, exact=False).first).to_be_visible(timeout=10_000)
