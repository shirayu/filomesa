"""E2E coverage for multi-tab assistant continuation convergence."""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable
from typing import Any

import pytest
import requests
from playwright.sync_api import Locator, Page, Response, Route, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_fresh_as_user
from tests.e2e.login_admission_helpers import post_login_with_retry
from tests.e2e.openai_mock_provider import E2EOpenAIProvider
from tests.factories import validate_json_object

REQUEST_TIMEOUT_SECONDS = 10


def _abort_sse(route: Route) -> None:
    route.abort()


def _prepare_page(page: Page) -> Page:
    page.route("**/api/models/running/stream", _abort_sse)
    return page


def _new_tab_from(page: Page) -> Page:
    return _prepare_page(page.context.new_page())


def _session_url(frontend_url: str, session_id: str) -> str:
    return f"{frontend_url}/chat/{session_id}"


def _message_list(page: Page) -> Locator:
    """Scope message text assertions to the message list so sidebar previews cannot match instead."""
    return page.get_by_test_id("message-list-viewport")


def _session_url_with_model(frontend_url: str, session_id: str, model: str) -> str:
    return f"{_session_url(frontend_url, session_id)}?model={model}"


def _ensure_model_selected(page: Page, model: str) -> None:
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


def _create_isolated_user(frontend_url: str, admin_credentials: dict[str, str]) -> dict[str, str]:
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

    username = f"t09-continue-{uuid.uuid4().hex[:12]}"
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


def _create_session(page: Page, frontend_url: str, title: str) -> tuple[str, int]:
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
    return session_id, revision


def _composer(page: Page) -> Locator:
    return page.locator("textarea").last


def _send_and_expect_persisted_stream(page: Page, text: str) -> Response:
    _composer(page).fill(text)
    return _expect_persisted_stream_after(page, lambda: page.get_by_test_id("chat-send-button").click())


def _expect_persisted_stream_after(page: Page, action: Callable[[], None]) -> Response:
    with page.expect_response(
        lambda response: (
            response.request.method == "POST" and re.search(r"/api/sessions/.+/messages", response.url) is not None
        ),
        timeout=20_000,
    ) as response_info:
        action()
    response = response_info.value
    assert _is_persisted_stream_response(response), (
        f"persisted stream failed: {response.status} {response.url} body={response.request.post_data_json}"
    )
    assert "text/event-stream" in response.headers.get("content-type", "")
    return response


def _is_persisted_stream_response(response: Response) -> bool:
    body = response.request.post_data_json
    return response.status == 200 and isinstance(body, dict) and "message" in body and "assistant_message_id" in body


def _stream_response_diagnostic(response: Response) -> str:
    return f"stream_status={response.status} stream_url={response.url} stream_request={response.request.post_data_json}"


def _expect_continue_stream_after(page: Page, session_id: str, action: Callable[[], None]) -> Response:
    with page.expect_response(
        lambda response: (
            response.request.method == "POST"
            and f"/api/sessions/{session_id}/messages/" in response.url
            and response.url.endswith("/continue")
        ),
        timeout=20_000,
    ) as response_info:
        action()
    response = response_info.value
    body = response.request.post_data_json
    assert response.status == 200, f"continue stream failed: {response.status} {response.url} body={body}"
    assert isinstance(body, dict) and "assistant_message_id" in body and "expected_revision" in body
    assert "text/event-stream" in response.headers.get("content-type", "")
    return response


def _continue_assistant_via_ui(page: Page, session_id: str, source_text: str) -> Response:
    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(source_text, exact=True)).first
    expect(message_item).to_be_visible(timeout=20_000)
    message_item.hover()
    return _expect_continue_stream_after(
        page,
        session_id,
        lambda: message_item.locator('button[title="Continue"]').click(timeout=5_000),
    )


def _metadata_payloads(response: Response) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    body = response.text()  # lint: allow-e2e-stream-body-read - parses terminal SSE metadata
    for line in body.splitlines():
        if not line.startswith("data:"):
            continue
        raw_payload = line.removeprefix("data:").strip()
        if raw_payload == "[DONE]":
            continue
        decoded: object = json.loads(raw_payload)
        decoded_payload = validate_json_object(decoded)
        if decoded_payload.get("type") == "metadata":
            payloads.append(decoded_payload)
    return payloads


def _wait_for_canonical_history_text(page: Page, frontend_url: str, session_id: str, text: str) -> None:
    deadline = time.monotonic() + 20
    last_response = ""
    last_probe = ""
    last_metadata = ""
    while time.monotonic() < deadline:
        response = page.request.get(
            f"{frontend_url}/api/sessions/{session_id}/export",
            headers=get_page_csrf_headers(page),
        )
        last_response = response.text()
        if response.ok and text in last_response:
            return
        probe = page.request.get(
            f"{frontend_url}/api/sessions/{session_id}/runtime/history/probe",
            headers=get_page_csrf_headers(page),
        )
        last_probe = probe.text()
        metadata = page.request.get(
            f"{frontend_url}/api/sessions/{session_id}/metadata",
            headers=get_page_csrf_headers(page),
        )
        last_metadata = metadata.text()
        time.sleep(0.25)
    raise AssertionError(
        f"canonical history did not contain {text!r}: export={last_response} "
        f"probe={last_probe} metadata={last_metadata}"
    )


@pytest.mark.e2e
def test_continue_terminal_stays_pending_until_the_other_tab_applies(
    page: Page,
    frontend_url: str,
    admin_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Tab A's persisted Continue terminal returns proof while tab B preserves its branch."""
    "plain-continue-terminal-canonical-convergence"
    provider = configured_e2e_openai_provider
    prompt = "t09 multi tab continue prompt"
    prefix = "t09 multi tab continue prefix"
    suffix = " t09 multi tab continue suffix"
    continued_answer = f"{prefix}{suffix}"
    provider.set_script(prompt, [prefix])
    provider.set_script(prefix, [suffix])

    tab_a = page
    isolated_credentials = _create_isolated_user(frontend_url, admin_credentials)
    login_fresh_as_user(tab_a, frontend_url, isolated_credentials)
    tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    _ensure_model_selected(tab_a, provider.wire_model_id)
    session_id, _revision = _create_session(tab_a, frontend_url, "t09 continue convergence")
    tab_a.goto(_session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    _ensure_model_selected(tab_a, provider.wire_model_id)

    send_response = _send_and_expect_persisted_stream(tab_a, prompt)
    expect(_message_list(tab_a).get_by_text(prefix, exact=True)).to_be_visible(timeout=20_000)
    try:
        _wait_for_canonical_history_text(tab_a, frontend_url, session_id, prefix)
    except AssertionError as error:
        raise AssertionError(f"{error} {_stream_response_diagnostic(send_response)}") from error

    tab_b = _new_tab_from(tab_a)
    tab_b.goto(_session_url(frontend_url, session_id))
    expect(_message_list(tab_b).get_by_text(prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(_message_list(tab_b).get_by_text(prefix, exact=True)).to_be_visible(timeout=20_000)

    continue_response = _continue_assistant_via_ui(tab_a, session_id, prefix)
    expect(_message_list(tab_a).get_by_text(continued_answer, exact=True)).to_be_visible(timeout=20_000)
    metadata_payloads = _metadata_payloads(continue_response)
    assert metadata_payloads, (
        f"continue stream did not include persisted metadata: {_stream_response_diagnostic(continue_response)}"
    )
    persisted_metadata = metadata_payloads[-1]
    assert persisted_metadata.get("session_revision") is not None
    assert "persisted_chat_message" in persisted_metadata
    evidence_by_step = persisted_metadata.get("evidence_by_step")
    assert isinstance(evidence_by_step, dict) and "continuation_message_persist" in evidence_by_step
    try:
        _wait_for_canonical_history_text(tab_a, frontend_url, session_id, continued_answer)
    except AssertionError as error:
        raise AssertionError(f"{error} {_stream_response_diagnostic(continue_response)}") from error

    indicator = tab_b.get_by_test_id("remote-change-indicator")
    expect(indicator).to_be_visible(timeout=20_000)
    expect(_message_list(tab_b).get_by_text(prefix, exact=True)).to_be_visible(timeout=5_000)
    expect(_message_list(tab_b).get_by_text(continued_answer, exact=True)).not_to_be_visible(timeout=5_000)

    indicator.get_by_role("button").click(timeout=5_000)
    expect(indicator).not_to_be_attached(timeout=20_000)
    expect(_message_list(tab_b).get_by_text(continued_answer, exact=True)).to_be_visible(timeout=20_000)
