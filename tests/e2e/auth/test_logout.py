"""E2E tests for user logout flow."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.locators import expect_any_attached, expect_denied


@pytest.mark.e2e
def test_authenticated_session_exposes_logout_control(
    page: Page, frontend_url: str, test_user_credentials: dict[str, str]
) -> None:
    """Verify an authenticated session exposes its logout control.

    This test verifies that:
    - The logout control is attached for the authenticated session
    """
    login_as_user(page, frontend_url, test_user_credentials)

    assert "login" not in page.url.lower()

    expect_any_attached(
        page,
        [page.get_by_test_id("logout-button")],
        what="logout control for an authenticated session",
    )


@pytest.mark.e2e
def test_session_persistence_on_reload(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that user session persists after page reload.

    This test verifies that:
    - User remains logged in after page reload
    - Session cookies/tokens are maintained
    """
    login_as_user(page, frontend_url, test_user_credentials)

    assert "login" not in page.url.lower()

    page.reload()
    expect(page).not_to_have_url(re.compile(r"/login(?:[/?#]|$)"))
    expect(page.get_by_test_id("logout-button")).to_be_visible()


@pytest.mark.e2e
def test_unauthenticated_redirect_to_login(page: Page, frontend_url: str) -> None:
    """Test that unauthenticated users see login requirement.

    This test verifies that:
    - Application handles unauthenticated access appropriately
    - Either redirects to login or shows login form
    """
    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(re.compile(r"/login(?:[/?#]|$)"))
    expect_denied(
        page,
        forbidden_url_part="chat",
        forbidden_locators=[page.get_by_test_id("logout-button")],
    )
