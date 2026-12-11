"""Shared browser and API helpers for representative multi-tab E2E tests."""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable
from math import ceil
from uuid import UUID

import requests
from playwright.sync_api import APIResponse, Locator, Page, Response, Route, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from filomesa.domain.value_objects.identifiers import SessionId
from tests.e2e.auth_helpers import get_page_csrf_headers
from tests.e2e.interaction_helpers import wait_for_stable_top
from tests.e2e.login_admission_helpers import post_login_with_retry
from tests.factories import validate_json_object

REQUEST_TIMEOUT_SECONDS = 10
CANONICAL_HISTORY_POLL_TIMEOUT_SECONDS = 20
CANONICAL_HISTORY_POLL_INTERVAL_SECONDS = 0.25
POLL_DIAGNOSTIC_MAX_CHARS = 2_000


def abort_sse(route: Route) -> None:
    route.abort()


def prepare_page(page: Page) -> Page:
    page.route("**/api/models/running/stream", abort_sse)
    return page


def use_tab_owned_running_models_stream(page: Page) -> Page:
    """Make the page open its own running-models SSE so ``page.route`` can scenario-script it.

    Playwright page routes do not intercept requests made by a SharedWorker, which owns the stream in a default tab.
    """
    page.add_init_script("Object.defineProperty(window, 'SharedWorker', { value: undefined, configurable: true });")
    return page


def new_tab_from(page: Page) -> Page:
    return prepare_page(page.context.new_page())


def session_url(frontend_url: str, session_id: SessionId) -> str:
    return f"{frontend_url}/chat/{session_id}"


def session_url_with_model(frontend_url: str, session_id: SessionId, model: str) -> str:
    return f"{session_url(frontend_url, session_id)}?model={model}"


def ensure_model_selected(page: Page, model: str) -> None:
    trigger = page.get_by_test_id("model-select-trigger")
    expect(trigger).to_be_visible(timeout=10_000)
    try:
        expect(trigger).to_contain_text(model, timeout=2_000)
        return
    except AssertionError:
        pass

    trigger.click(timeout=5_000)
    option = page.get_by_role("button").filter(has_text=model).last
    expect(option).to_be_visible(timeout=10_000)
    option.click(timeout=5_000)
    expect(trigger).to_contain_text(model, timeout=10_000)


def expect_login(page: Page) -> None:
    expect(page.locator('input[name="username"]')).to_be_visible(timeout=10_000)
    expect(page.locator('input[name="password"]')).to_be_visible(timeout=10_000)


def create_isolated_user(frontend_url: str, admin_credentials: dict[str, str]) -> dict[str, str]:
    session = requests.Session()
    session.headers["Origin"] = frontend_url
    login_response = post_login_with_retry(
        lambda: session.post(
            f"{frontend_url}/auth/login",
            data={"username": admin_credentials["username"], "password": admin_credentials["password"]},
            timeout=REQUEST_TIMEOUT_SECONDS,
        ),
        status_code=lambda response: response.status_code,
        response_headers=lambda response: response.headers,
    )
    assert login_response.ok, login_response.text

    username = f"multi-tab-{uuid.uuid4().hex[:12]}"
    password = "TestPassword123!"
    csrf_token = session.cookies.get("filomesa_csrf_token")
    assert csrf_token is not None
    create_response = session.post(
        f"{frontend_url}/api/admin/users",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": password,
            "role": "user",
        },
        headers={"X-CSRF-Token": csrf_token},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    assert create_response.status_code == 201, create_response.text
    return {"username": username, "password": password}


def create_session(page: Page, frontend_url: str, title: str) -> tuple[SessionId, int]:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    session = validate_json_object(response.json())["session"]
    session_object = validate_json_object(session)
    session_id = session_object["id"]
    revision = session_object["revision"]
    assert isinstance(session_id, str), session_object
    assert isinstance(revision, int), session_object
    return UUID(session_id), revision


def session_list_item(page: Page, session_id: SessionId) -> Locator:
    item = page.locator(f'a[href="/chat/{session_id}"]').locator("xpath=..")
    expect(item).to_be_visible(timeout=20_000)
    return item


def logout_via_ui(page: Page) -> None:
    page.locator('button[title="Logout"]').click()
    page.get_by_role("button", name="Logout", exact=True).click()


def update_session_title_via_ui(page: Page, session_id: SessionId, title: str) -> None:
    session_item = session_list_item(page, session_id)
    session_item.hover()
    session_item.locator('button[title="Edit title"]').click(timeout=5_000)
    fill_session_title_input(page, title)
    expect_session_title_saved(
        page, session_id, lambda: page.get_by_role("button", name="Save", exact=True).click(timeout=5_000)
    )


def fill_session_title_input(page: Page, title: str) -> None:
    title_input = page.get_by_placeholder("Enter session title...")
    expect(title_input).to_be_visible(timeout=5_000)
    expect(title_input).to_be_enabled(timeout=5_000)
    title_input.fill(title, timeout=5_000)


def expect_session_title_saved(page: Page, session_id: SessionId, action: Callable[[], None]) -> None:
    with page.expect_response(
        lambda response: (
            response.request.method == "PATCH"
            and f"/api/sessions/{session_id}" in response.url
            and response.status == 200
        ),
        timeout=20_000,
    ):
        action()


def expect_session_deleted(page: Page, session_id: SessionId, action: Callable[[], None]) -> None:
    with page.expect_response(
        lambda response: (
            response.request.method == "DELETE"
            and f"/api/sessions/{session_id}" in response.url
            and response.status == 200
        ),
        timeout=20_000,
    ):
        action()


def composer(page: Page) -> Locator:
    return page.locator("textarea").last


def message_list(page: Page) -> Locator:
    """Scope message text assertions to the message list so sidebar previews cannot match instead."""
    return page.get_by_test_id("message-list-viewport")


def send(page: Page, text: str) -> None:
    composer(page).fill(text)
    with page.expect_response(
        lambda response: (
            response.request.method == "POST"
            and (
                "/api/chat/completions" in response.url
                or re.search(r"/api/sessions/.+/messages", response.url) is not None
            )
        ),
        timeout=10_000,
    ):
        page.get_by_test_id("chat-send-button").click()


def send_and_expect_persisted_stream(page: Page, text: str) -> Response:
    composer(page).fill(text)
    return expect_persisted_stream_after(page, lambda: page.get_by_test_id("chat-send-button").click())


def _remaining_poll_timeout_ms(deadline: float) -> int:
    remaining_seconds = deadline - time.monotonic()
    if remaining_seconds <= 0:
        return 0
    return max(1, ceil(remaining_seconds * 1_000))


def _bounded_diagnostic_text(value: str) -> str:
    if len(value) <= POLL_DIAGNOSTIC_MAX_CHARS:
        return value
    return value[:POLL_DIAGNOSTIC_MAX_CHARS] + "... truncated ..."


def _poll_response_diagnostic(
    response: APIResponse,
) -> str:  # lint: allow-e2e-stream-body-read - finite polling API response diagnostic
    return f"status={response.status} ok={str(response.ok).lower()} body={_bounded_diagnostic_text(response.text())}"


def _poll_request(
    page: Page,
    *,
    endpoint: str,
    operation: str,
    session_id: SessionId,
    deadline: float,
    response_diagnostics: dict[str, str],
) -> APIResponse:
    timeout_ms = _remaining_poll_timeout_ms(deadline)
    if timeout_ms == 0:
        raise AssertionError(
            f"canonical history polling deadline exceeded before request: operation={operation} "
            f"endpoint={endpoint} session_id={session_id} "
            f"last_response={response_diagnostics['export']} "
            f"last_probe={response_diagnostics['runtime-history-probe']} "
            f"last_metadata={response_diagnostics['metadata']}"
        )

    try:
        response = page.request.get(
            endpoint,
            headers=get_page_csrf_headers(page),
            timeout=timeout_ms,
        )
    except PlaywrightTimeoutError as error:
        response_diagnostics[operation] = f"timeout after {timeout_ms}ms"
        error_text = _bounded_diagnostic_text(str(error))
        raise AssertionError(
            f"canonical history polling request timed out: operation={operation} endpoint={endpoint} "
            f"session_id={session_id} timeout_ms={timeout_ms} error={error_text} "
            f"last_response={response_diagnostics['export']} "
            f"last_probe={response_diagnostics['runtime-history-probe']} "
            f"last_metadata={response_diagnostics['metadata']}"
        ) from error

    response_diagnostics[operation] = _poll_response_diagnostic(response)
    return response


def wait_for_canonical_history_text(page: Page, frontend_url: str, session_id: SessionId, text: str) -> None:
    deadline = time.monotonic() + CANONICAL_HISTORY_POLL_TIMEOUT_SECONDS
    response_diagnostics = {
        "export": "not-requested",
        "runtime-history-probe": "not-requested",
        "metadata": "not-requested",
    }
    while time.monotonic() < deadline:
        response = _poll_request(
            page,
            endpoint=f"{frontend_url}/api/sessions/{session_id}/export",
            operation="export",
            session_id=session_id,
            deadline=deadline,
            response_diagnostics=response_diagnostics,
        )
        response_body = response.text()
        if response.ok and text in response_body:
            return
        probe = _poll_request(
            page,
            endpoint=f"{frontend_url}/api/sessions/{session_id}/runtime/history/probe",
            operation="runtime-history-probe",
            session_id=session_id,
            deadline=deadline,
            response_diagnostics=response_diagnostics,
        )
        _ = probe
        metadata = _poll_request(
            page,
            endpoint=f"{frontend_url}/api/sessions/{session_id}/metadata",
            operation="metadata",
            session_id=session_id,
            deadline=deadline,
            response_diagnostics=response_diagnostics,
        )
        _ = metadata
        time.sleep(CANONICAL_HISTORY_POLL_INTERVAL_SECONDS)
    raise AssertionError(
        f"canonical history did not contain {text!r}: export={response_diagnostics['export']} "
        f"probe={response_diagnostics['runtime-history-probe']} metadata={response_diagnostics['metadata']}"
    )


def send_and_expect_canonical_persisted(
    page: Page, frontend_url: str, session_id: SessionId, text: str, answer: str
) -> Response:
    """Send a message and wait until both the sender's display and canonical history settle.

    Use this for ordinary multi-tab convergence sends where a later step (e.g. another tab's
    recovery) depends on the assistant answer already being durably saved, not merely rendered
    in the sending tab. Scenarios with an intentional barrier between stream completion and
    canonical persistence should keep calling `send_and_expect_persisted_stream()` directly.
    """
    stream_response = send_and_expect_persisted_stream(page, text)
    expect(page.get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
    try:
        wait_for_canonical_history_text(page, frontend_url, session_id, answer)
    except AssertionError as error:
        raise AssertionError(f"{error} {stream_response_diagnostic(stream_response)}") from error
    return stream_response


def expect_persisted_stream_after(page: Page, action: Callable[[], None]) -> Response:
    with page.expect_response(
        lambda response: (
            response.request.method == "POST" and re.search(r"/api/sessions/.+/messages", response.url) is not None
        ),
        timeout=20_000,
    ) as response_info:
        action()
    response = response_info.value
    assert is_persisted_stream_response(response), (
        f"persisted stream failed: {response.status} {response.url} body={response.request.post_data_json}"
    )
    assert "text/event-stream" in response.headers.get("content-type", "")
    return response


def is_persisted_stream_response(response: Response) -> bool:
    if response.request.method != "POST":
        return False
    if re.search(r"/api/sessions/.+/messages", response.url) is None:
        return False
    if response.status != 200:
        return False
    body = response.request.post_data_json
    return isinstance(body, dict) and "message" in body and "assistant_message_id" in body


def stream_response_diagnostic(response: Response) -> str:
    return f"stream_status={response.status} stream_url={response.url} stream_request={response.request.post_data_json}"


def edit_and_submit_via_ui(page: Page, original_prompt: str, edited_prompt: str) -> Response:
    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(original_prompt, exact=True)).first
    expect(message_item).to_be_visible(timeout=5_000)
    message_item.evaluate("element => element.scrollIntoView({ block: 'center', inline: 'nearest' })")
    wait_for_stable_top(message_item)
    message_item.hover()
    message_item.get_by_role("button", name="Actions").click(timeout=5_000)
    page.get_by_role("menuitem", name="Edit").click(timeout=5_000)

    editor = page.locator("fieldset").filter(has=page.get_by_role("textbox", name="Edit"))
    edit_textbox = editor.get_by_role("textbox", name="Edit")
    expect(edit_textbox).to_be_visible(timeout=5_000)
    edit_textbox.fill(edited_prompt)
    return expect_persisted_stream_after(page, lambda: editor.get_by_role("button", name="Resend").click())


__all__ = [
    "REQUEST_TIMEOUT_SECONDS",
    "composer",
    "create_isolated_user",
    "create_session",
    "edit_and_submit_via_ui",
    "ensure_model_selected",
    "expect_login",
    "expect_persisted_stream_after",
    "expect_session_deleted",
    "expect_session_title_saved",
    "fill_session_title_input",
    "is_persisted_stream_response",
    "logout_via_ui",
    "new_tab_from",
    "prepare_page",
    "send",
    "send_and_expect_canonical_persisted",
    "send_and_expect_persisted_stream",
    "session_list_item",
    "session_url",
    "session_url_with_model",
    "stream_response_diagnostic",
    "update_session_title_via_ui",
    "wait_for_canonical_history_text",
]
