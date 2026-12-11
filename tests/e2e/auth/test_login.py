"""E2E tests for user authentication and login flow."""

import re

import pytest
from playwright.sync_api import Page, Response, Route, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.locators import expect_denied


@pytest.mark.e2e
def test_login_page_loads(page: Page, frontend_url: str) -> None:
    """Test that the login page loads successfully.

    This test verifies that:
    - The login page is accessible
    - Required form elements are present
    """
    page.goto(f"{frontend_url}/login")
    page.wait_for_load_state("load")

    assert "login" in page.url.lower()

    username_input = page.get_by_placeholder("username", exact=False).or_(page.locator('input[name="username"]'))
    password_input = page.get_by_placeholder("password", exact=False).or_(page.locator('input[name="password"]'))

    expect(username_input).to_be_visible(timeout=5000)
    expect(password_input).to_be_visible(timeout=5000)


@pytest.mark.e2e
def test_login_with_admin_credentials(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Test successful login with admin credentials.

    This test verifies that:
    - Admin user can log in successfully
    - User is redirected after successful login
    - Session is established
    """
    login_as_user(page, frontend_url, admin_credentials)

    assert "login" not in page.url.lower(), f"Still on login page after login attempt: {page.url}"


@pytest.mark.e2e
def test_login_with_test_user_credentials(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test successful login with regular user credentials.

    This test verifies that:
    - Regular user can log in successfully
    - User is redirected after successful login
    """
    login_as_user(page, frontend_url, test_user_credentials)

    assert "login" not in page.url.lower(), f"Still on login page after login attempt: {page.url}"


@pytest.mark.e2e
def test_login_form_with_worker_credentials(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Submit the production login form and verify authenticated UI after API success."""
    page.goto(f"{frontend_url}/login")
    page.locator('input[name="username"]').fill(worker_test_user_credentials["username"])
    page.locator('input[name="password"]').fill(worker_test_user_credentials["password"])

    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/auth/login")
    ) as response_info:
        page.get_by_role("button", name="login", exact=False).click()

    response: Response = response_info.value
    assert response.ok, f"Browser login failed with status {response.status}: {response.text()}"
    expect(page).not_to_have_url(re.compile(r"/login(?:[/?#]|$)"))
    expect(page.get_by_test_id("logout-button")).to_be_visible()


@pytest.mark.e2e
def test_unauthorized_surface_is_rejected(page: Page, frontend_url: str) -> None:
    """Test login failure with invalid credentials.

    This test verifies that:
    - Invalid credentials are rejected
    - Error message is displayed
    - User remains on login page
    """
    page.goto(f"{frontend_url}/login")
    page.wait_for_load_state("load")

    page.locator('input[name="username"]').fill("invaliduser")
    page.locator('input[name="password"]').fill("InvalidPassword123!")

    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/auth/login")
    ) as response_info:
        page.get_by_role("button", name="login", exact=False).click()

    response = response_info.value
    assert response.status == 401, f"Invalid credentials were not rejected: {response.status} {response.text()}"
    error_alert = page.get_by_role("alert")
    expect(error_alert).to_be_visible()
    expect(error_alert).not_to_be_empty()

    expect(page).to_have_url(re.compile(r"/login(?:[/?#]|$)"))

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(re.compile(r"/login(?:[/?#]|$)"))
    expect_denied(
        page,
        forbidden_url_part="chat",
        forbidden_locators=[page.get_by_test_id("logout-button")],
    )


@pytest.mark.e2e
def test_login_form_validation(page: Page, frontend_url: str) -> None:
    """Test login form validation.

    This test verifies that:
    - Empty fields are validated
    - Form provides feedback for missing required fields
    """
    page.goto(f"{frontend_url}/login")
    page.wait_for_load_state("load")

    username_input = page.locator('input[name="username"]')
    password_input = page.locator('input[name="password"]')
    login_requests: list[str] = []

    def record_login_request(route: Route) -> None:
        login_requests.append(route.request.url)
        route.continue_()

    page.route(f"{frontend_url}/auth/login", record_login_request)
    page.get_by_role("button", name="login", exact=False).click()

    expect(username_input).to_have_js_property("validity.valueMissing", True)
    expect(password_input).to_have_js_property("validity.valueMissing", True)
    assert not login_requests, f"Empty login form submitted a request: {login_requests}"
    expect(page).to_have_url(re.compile(r"/login(?:[/?#]|$)"))
