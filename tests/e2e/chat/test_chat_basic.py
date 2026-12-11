"""E2E tests for basic chat functionality."""

import json
import re
from uuid import UUID

import pytest
from playwright.sync_api import Page, Route, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user

# test_user_credentials is the shared account used by every xdist worker; parallel
# Some smoke tests intentionally cover an unqualified chat route. Model-dependent
# scenarios pass a provider-qualified model explicitly; see
# test_model_selection_isolation.py for the isolated selection regression.
_CHAT_URL_PATTERN = re.compile(r".*/chat(?:\?.*)?$")


@pytest.mark.e2e
def test_chat_page_accessible_after_login(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that chat page is accessible after login.

    This test verifies that:
    - Authenticated users can access chat page
    - Chat interface elements are present
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_CHAT_URL_PATTERN)


@pytest.mark.e2e
def test_new_chat_session_creation(page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]) -> None:
    """Navigate from a saved conversation to a clean new-chat composer."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    previous_message = "Saved conversation before New Chat navigation"
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={
            "session_title": "Saved conversation before New Chat",
            "messages": [{"role": "user", "parts": [{"type": "text", "text": previous_message}]}],
        },
    )
    assert response.ok, response.text()
    session_id = UUID(response.json()["session"]["id"])
    page.goto(f"{frontend_url}/chat/{session_id}")
    expect(page).to_have_url(re.compile(rf"/chat/{re.escape(str(session_id))}(?:[?#].*)?$"))
    previous_message_locator = page.get_by_test_id("message-list-viewport").get_by_text(previous_message, exact=True)
    expect(previous_message_locator).to_be_visible()

    new_chat_link = page.get_by_role("link", name="New Chat", exact=True)
    expect(new_chat_link).to_be_visible()
    new_chat_link.click()
    expect(page).to_have_url(_CHAT_URL_PATTERN)
    expect(page.get_by_role("textbox").last).to_be_visible()
    expect(previous_message_locator).not_to_be_visible()


@pytest.mark.e2e
def test_chat_input_field_present(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that chat input field is present and functional.

    This test verifies that:
    - Chat input field exists
    - User can type in the input field
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_CHAT_URL_PATTERN)

    chat_input = page.get_by_role("textbox").last
    expect(chat_input).to_be_visible()
    chat_input.fill("Hello, this is a test message")
    expect(chat_input).to_have_value("Hello, this is a test message")


@pytest.mark.e2e
def test_model_selector_present(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that model selector is present in chat interface.

    This test verifies that:
    - Model selection UI element exists
    - User can view available models
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/chat")
    expect(page).to_have_url(_CHAT_URL_PATTERN)

    expect(page.get_by_test_id("model-select-trigger")).to_be_visible()


def _large_model_selector_payload(model_count: int = 240) -> dict[str, object]:
    models: list[dict[str, object]] = [
        {
            "id": f"smoke-model-{index:03d}",
            "name": f"Smoke model {index:03d}",
            "created": 0,
            "object": "model",
            "owned_by": "smoke",
            "provider": "smoke-provider",
            "provider_name": "Smoke provider",
            "model_family": "smoke",
            "canonical_model_key": f"mk1:smoke-model-{index:03d}:aaaaaaaa",
            "model_match_key": f"mm1:smoke-model-{index:03d}",
            "capabilities": {},
            "supports_model_management": False,
        }
        for index in range(model_count)
    ]
    return {"models": models, "partial_errors": None}


@pytest.mark.e2e
def test_model_selector_virtualizes_large_catalog(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """Smoke the production VList boundary with a deterministic large catalog."""
    model_count = 240
    payload = _large_model_selector_payload(model_count)

    def fulfill_models(route: Route) -> None:
        route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))

    page.route("**/api/models", fulfill_models)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model=smoke-model-000")

    trigger = page.locator('[data-testid="model-select-trigger"]:visible').first
    expect(trigger).to_be_visible()
    trigger.click()

    grouping_toggle = page.get_by_test_id("model-select-grouping-toggle")
    expect(grouping_toggle).to_be_visible()
    grouping_toggle.click()

    scroll_owner = page.get_by_test_id("model-select-scroll-owner")
    expect(scroll_owner).to_be_visible()
    sticky_header = page.get_by_test_id("model-select-group-header").last
    expect(sticky_header).to_be_visible()
    expect(sticky_header).to_have_attribute("tabindex", "-1")

    initial_rows = page.get_by_test_id("model-select-virtual-row")
    initial_row_count = initial_rows.count()
    assert initial_row_count < model_count
    assert initial_row_count > 0

    first_model_row = page.locator('[data-row-kind="model"]:visible').first
    first_model_button = first_model_row.get_by_role("button", name=re.compile("Smoke model 000"))

    first_model_button.focus()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(page.locator('[data-row-kind="model"]:has(:focus)')).to_have_count(1)

    scroll_owner.hover()
    page.mouse.wheel(0, 20_000)
    last_model_row = page.locator('[data-model-select-row-key="model:smoke-model-239"]')
    expect(last_model_row).to_be_visible()
    expect(sticky_header).to_be_visible()

    sticky_header.click()
    expect(sticky_header).to_be_visible()


@pytest.mark.e2e
def test_chat_navigation_from_homepage(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test navigation to chat from homepage.

    This test verifies that:
    - User can navigate to chat from homepage
    - Navigation links work correctly
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(frontend_url)
    chat_link = page.get_by_role("link", name="New Chat", exact=True)
    expect(chat_link).to_be_visible()
    chat_link.click()
    expect(page).to_have_url(_CHAT_URL_PATTERN)
