"""E2E tests for user settings functionality."""

import pytest
from playwright.sync_api import Page, Response, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user

_USER_SETTINGS_URL = "/api/users/me/settings"
_DISPLAY_SETTINGS_URL = f"{_USER_SETTINGS_URL}/display"


def _read_display_timezone(page: Page, frontend_url: str) -> str:
    response = page.request.get(f"{frontend_url}{_USER_SETTINGS_URL}")
    assert response.ok, f"Settings read failed with status {response.status}: {response.text()}"
    timezone = response.json()["settings"]["display"]["timezone"]
    assert timezone in {"localtime", "UTC"}
    return timezone


@pytest.mark.e2e
def test_settings_page_accessible(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that settings/settings page is accessible.

    This test verifies that:
    - User can access settings/settings page
    - Settings page loads successfully
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/settings")
    expect(page).to_have_url(f"{frontend_url}/settings")


@pytest.mark.e2e
def test_settings_persistence(page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]) -> None:
    """Save a display setting in the browser and read it back after reload."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    initial_timezone = _read_display_timezone(page, frontend_url)
    selected_timezone = "UTC" if initial_timezone == "localtime" else "localtime"
    selected_label = "UTC" if selected_timezone == "UTC" else "Local Time"

    try:
        page.goto(f"{frontend_url}/settings/display")
        timezone = page.get_by_test_id("settings-display-timezone")
        expect(timezone).to_be_visible()
        timezone.click()
        page.get_by_role("option", name=selected_label, exact=True).click()
        expect(timezone).to_contain_text(selected_label)

        save_button = page.get_by_role("button", name="Save", exact=True)
        with page.expect_response(
            lambda response: response.url.endswith(_DISPLAY_SETTINGS_URL) and response.request.method == "PUT"
        ) as save_response:
            save_button.click()
        response: Response = save_response.value
        assert response.ok, f"Settings save failed with status {response.status}: {response.text()}"

        page.reload()
        expect(timezone).to_be_visible()
        expect(timezone).to_contain_text(selected_label)
        assert _read_display_timezone(page, frontend_url) == selected_timezone
    finally:
        restore_response = page.request.put(
            f"{frontend_url}{_DISPLAY_SETTINGS_URL}",
            headers=get_page_csrf_headers(page),
            data={"timezone": initial_timezone},
        )
        assert restore_response.ok, (
            f"Settings restore failed with status {restore_response.status}: {restore_response.text()}"
        )
