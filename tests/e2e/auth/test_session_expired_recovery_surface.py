"""E2E coverage for the session-expired non-modal recovery surface.

Verifies that while AuthExpiredOverlay is shown: (1) the visible chat content
behind the overlay stays hit-testable (background export control and Card
form are both reachable, not blocked by the backdrop), and (2) exporting a
saved chat during expiry downloads the mounted-snapshot fallback instead of
retrying the (currently unauthenticated) server export API.
"""

from __future__ import annotations

import re

import pytest
import requests
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_fresh_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

SESSION_URL_RE = re.compile(r"/chat/[0-9a-f-]{36}(?:\?.*)?$")
REQUEST_TIMEOUT_SECONDS = 10


def _composer(page: Page):
    return page.locator("textarea").last


def _message_list(page: Page):
    return page.get_by_test_id("message-list-viewport")


def _goto_chat(page: Page, frontend_url: str, provider: E2EOpenAIProvider) -> None:
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=10_000)


def _send(page: Page, text: str) -> None:
    _composer(page).fill(text)
    with page.expect_response(
        lambda response: (
            response.request.method == "POST"
            and (
                re.search(r"/api/sessions/.+/messages", response.url) is not None
                or response.url.endswith("/api/sessions")
            )
        ),
        timeout=10_000,
    ) as response_info:
        page.get_by_test_id("chat-send-button").click()
    assert response_info.value.status < 400


def _wait_for_saved_session(page: Page) -> str:
    expect(page).to_have_url(SESSION_URL_RE, timeout=20_000)
    return page.url.rsplit("/", 1)[-1]


def _backend_logout_without_browser_navigation(page: Page, frontend_url: str) -> None:
    """Invalidate the backend session directly, without the frontend's local-first logout cleanup.

    Mirrors tests/e2e/multi_tab/test_multi_tab_auth_refresh.py: a raw POST to /auth/logout
    revokes the browser session server-side while leaving this page's in-memory auth state
    (and cached user) untouched, so the next production recovery attempt observes a real 401.
    """
    cookies: dict[str, str] = {}
    for cookie in page.context.cookies():
        name = cookie.get("name")
        value = cookie.get("value")
        if isinstance(name, str) and isinstance(value, str):
            cookies[name] = value
    response = requests.post(
        f"{frontend_url}/auth/logout",
        headers=get_page_csrf_headers(page),
        cookies=cookies,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    assert response.status_code == 200, response.text


def _trigger_expired_overlay(page: Page, frontend_url: str) -> None:
    """Force the production auth-required path: revoke the backend session, then let the
    visibility-recovery auth query observe the resulting 401 through the real recovery flow.
    """
    _backend_logout_without_browser_navigation(page, frontend_url)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expected_dialog = page.get_by_role("dialog", name="Session expired")
    expect(expected_dialog).to_be_visible(timeout=20_000)


@pytest.mark.e2e
def test_expired_overlay_keeps_background_export_hit_testable(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """The Card form is interactive and the background export control stays reachable."""
    provider = configured_e2e_openai_provider
    prompt = "session expired overlay recovery prompt"
    answer = "session expired overlay recovery answer"
    provider.set_script(prompt, [answer])

    login_fresh_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, prompt)
    _wait_for_saved_session(page)
    expect(_message_list(page).get_by_text(answer)).to_be_visible(timeout=20_000)

    _trigger_expired_overlay(page, frontend_url)

    dialog = page.get_by_role("dialog", name="Session expired")
    username_input = dialog.get_by_label("Username")
    expect(username_input).to_be_visible(timeout=5_000)
    username_input.click()
    expect(username_input).to_be_focused()

    export_button = page.get_by_role("button", name=re.compile(r"^Export as", re.IGNORECASE))
    expect(export_button).to_be_visible(timeout=5_000)
    export_button.click(timeout=5_000)


@pytest.mark.e2e
def test_expired_export_downloads_mounted_snapshot_without_server_call(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Exporting during expiry serializes the mounted snapshot and never calls the export API."""
    provider = configured_e2e_openai_provider
    prompt = "session expired export fallback prompt"
    answer = "session expired export fallback answer"
    provider.set_script(prompt, [answer])

    login_fresh_as_user(page, frontend_url, worker_test_user_credentials)
    _goto_chat(page, frontend_url, provider)
    _send(page, prompt)
    _wait_for_saved_session(page)
    expect(_message_list(page).get_by_text(answer)).to_be_visible(timeout=20_000)

    _trigger_expired_overlay(page, frontend_url)

    export_api_calls: list[str] = []
    page.on(
        "request",
        lambda request: (
            export_api_calls.append(request.url) if re.search(r"/api/sessions/.+/export", request.url) else None
        ),
    )

    export_button = page.get_by_role("button", name=re.compile(r"^Export as", re.IGNORECASE))
    with page.expect_download(timeout=10_000) as download_info:
        export_button.click(timeout=5_000)
    download = download_info.value

    assert download.suggested_filename.endswith(".json"), download.suggested_filename
    download_path = download.path()
    assert download_path is not None
    content = download_path.read_text(encoding="utf-8")
    assert prompt in content, "expected the mounted prompt text in the expired export fallback payload"
    assert answer in content, "expected the mounted answer text in the expired export fallback payload"

    assert export_api_calls == [], f"expired export must not call the server export API, saw: {export_api_calls}"
