"""Browser coverage for same-tab composer text draft recovery."""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

COMPOSER_DRAFT_KEY = "composer_text_draft"


def _composer(page: Page):
    return page.locator("textarea").last


def _goto_chat(page: Page, frontend_url: str, provider: E2EOpenAIProvider) -> None:
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=10_000)


def _set_draft_persistence(page: Page, frontend_url: str, enabled: bool) -> None:
    page.goto(f"{frontend_url}/settings/chat")
    control = page.get_by_role("checkbox", name="Restore typed text after a browser reload")
    expect(control).to_be_visible(timeout=10_000)
    if control.is_checked() != enabled:
        control.click()
        with page.expect_response(
            lambda response: response.request.method == "PUT" and response.url.endswith("/api/users/me/settings/chat"),
            timeout=10_000,
        ):
            page.get_by_role("button", name="Save").click()
    if enabled:
        expect(control).to_be_checked()
    else:
        expect(control).not_to_be_checked()


@pytest.mark.e2e
def test_composer_text_restores_after_same_tab_hard_reload(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    login_as_user(page, frontend_url, worker_test_user_credentials)
    _set_draft_persistence(page, frontend_url, True)
    _goto_chat(page, frontend_url, configured_e2e_openai_provider)

    draft = "same tab hard reload draft"
    _composer(page).fill(draft)
    page.reload()

    expect(_composer(page)).to_have_value(draft, timeout=10_000)


@pytest.mark.e2e
def test_composer_text_does_not_restore_on_initial_navigation_or_identity_mismatch(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    login_as_user(page, frontend_url, worker_test_user_credentials)
    _set_draft_persistence(page, frontend_url, True)
    _goto_chat(page, frontend_url, configured_e2e_openai_provider)

    _composer(page).fill("navigate-only draft")
    page.goto(f"{frontend_url}/")
    _goto_chat(page, frontend_url, configured_e2e_openai_provider)
    expect(_composer(page)).to_have_value("")

    page.evaluate(
        "([key, value]) => sessionStorage.setItem(key, value)",
        [
            COMPOSER_DRAFT_KEY,
            json.dumps(
                {
                    "version": 1,
                    "user_id": "00000000-0000-4000-8000-000000000099",
                    "chat_boundary_key": "chat-boundary:new",
                    "text": "foreign identity draft",
                }
            ),
        ],
    )
    page.reload()

    expect(_composer(page)).to_have_value("")
    page.wait_for_function("key => sessionStorage.getItem(key) === null", arg=COMPOSER_DRAFT_KEY)


@pytest.mark.e2e
def test_composer_text_persistence_setting_off_clears_existing_draft(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    login_as_user(page, frontend_url, worker_test_user_credentials)
    _set_draft_persistence(page, frontend_url, True)
    _goto_chat(page, frontend_url, configured_e2e_openai_provider)
    _composer(page).fill("draft cleared when disabled")

    _set_draft_persistence(page, frontend_url, False)
    _goto_chat(page, frontend_url, configured_e2e_openai_provider)
    expect(_composer(page)).to_have_value("")
    page.wait_for_function("key => sessionStorage.getItem(key) === null", arg=COMPOSER_DRAFT_KEY)
