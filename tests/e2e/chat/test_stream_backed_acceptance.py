"""Stream-backed chat action acceptance E2E coverage."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any, cast
from uuid import UUID

import pytest
from playwright.sync_api import Locator, Page, Response, expect

from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationStepKind
from tests.e2e.auth_helpers import export_settled_session, get_page_csrf_headers, login_as_user
from tests.e2e.interaction_helpers import wait_for_stable_top
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate
from tests.factories import validate_json_array, validate_json_object

pytestmark = pytest.mark.e2e_browser_oracle


def expect_visible(locator: Locator, description: str, timeout: int = 20_000) -> Locator:
    try:
        expect(locator).to_be_visible(timeout=timeout)
    except AssertionError as error:
        raise AssertionError(f"{description} was not visible") from error
    return locator


def message_list(page: Page) -> Locator:
    """Scope message text assertions to the message list so sidebar previews cannot match instead."""
    return page.get_by_test_id("message-list-viewport")


def expect_saved(page: Page) -> None:
    expect_visible(page.get_by_text("Saved messages"), "saved proof indicator")


def expect_model_selected(page: Page, model: str) -> None:
    model_trigger = (
        page.get_by_test_id("chat-layout-header").locator('[data-testid="model-select-trigger"]:visible').first
    )
    expect(model_trigger).to_contain_text(model, timeout=10_000)
    assert model_trigger.inner_text() == model


def ensure_model_selected(page: Page, model: str) -> None:
    combobox = page.get_by_test_id("chat-layout-header").locator('[data-testid="model-select-trigger"]:visible').first
    mobile_toggle = page.get_by_test_id("mobile-model-select-trigger")
    panel_opened_via_mobile_toggle = False
    try:
        expect_visible(combobox, "model combobox", timeout=3_000)
    except AssertionError:
        expect_visible(mobile_toggle, "mobile model select toggle").click()
        expect_visible(combobox, "model combobox")
        panel_opened_via_mobile_toggle = True
    try:
        expect(combobox).to_contain_text(model, timeout=3_000)
        if combobox.inner_text() == model:
            return
    except AssertionError:
        pass
    if not panel_opened_via_mobile_toggle:
        expect_visible(combobox, "model combobox").click()
    model_button = page.get_by_role("dialog").get_by_role("button").filter(has_text=model).first
    expect_visible(model_button, f"model option {model!r}").click()
    expect_model_selected(page, model)


def composer(page: Page) -> Locator:
    return expect_visible(page.locator("textarea").last, "chat composer")


def create_saved_session(page: Page, frontend_url: str, title: str) -> str:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    return response.json()["session"]["id"]


def goto_saved_chat(page: Page, frontend_url: str, session_id: str, provider: E2EOpenAIProvider) -> None:
    page.goto(f"{frontend_url}/chat/{session_id}?model={provider.wire_model_id}")
    ensure_model_selected(page, provider.wire_model_id)


def stream_response_start_after(page: Page, action: Callable[[], None], url_pattern: str) -> Response:
    with page.expect_response(
        lambda response: response.request.method == "POST" and re.search(url_pattern, response.url) is not None,
        timeout=20_000,
    ) as response_info:
        action()
    response = response_info.value
    assert response.status == 200, f"stream response failed: {response.status} {response.url}"
    assert "text/event-stream" in response.headers.get("content-type", "")
    return response


def stream_response_after(page: Page, action: Callable[[], None], url_pattern: str) -> Response:
    return stream_response_start_after(page, action, url_pattern)


def send_message(page: Page, text: str) -> Response:
    return start_message_stream(page, text)


def start_message_stream(page: Page, text: str) -> Response:
    composer(page).fill(text)
    # Waited for outside stream_response_start_after's own timeout window: the Send
    # button unmounts (replaced by Stop) while the previous stream's automation
    # runtime finalize is still in flight, so its reappearance and the POST response
    # need independent budgets rather than sharing one clock. The mutation gate can
    # still disable the button after it reappears while canonical recovery is pending.
    send_button = expect_visible(page.get_by_test_id("chat-send-button"), "send button")
    expect(send_button).to_be_enabled(timeout=20_000)
    return stream_response_start_after(
        page,
        lambda: send_button.click(),
        r"/api/sessions/.+/messages$",
    )


def click_message_action(page: Page, text: str, label: str) -> Response:
    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(text, exact=True)).first
    expect_visible(message_item, f"message item for {text!r}", timeout=10_000)
    message_item.hover()
    return stream_response_after(
        page,
        lambda: expect_visible(message_item.get_by_label(label), f"{label} action").click(timeout=5_000),
        r"/api/sessions/.+/messages(?:/.+/continue)?$",
    )


def edit_and_submit(page: Page, original_prompt: str, edited_prompt: str) -> Response:
    message_item = page.locator("[data-message-id]").filter(has=page.get_by_text(original_prompt, exact=True)).first
    expect_visible(message_item, f"message item for {original_prompt!r}", timeout=10_000)
    message_item.evaluate("element => element.scrollIntoView({ block: 'center', inline: 'nearest' })")
    wait_for_stable_top(message_item)
    message_item.hover()
    expect_visible(message_item.get_by_role("button", name="Actions", exact=True), "message actions").click(
        timeout=5_000
    )
    page.get_by_role("menuitem", name="Edit", exact=True).click(timeout=5_000)

    editor = page.locator("fieldset").filter(has=page.get_by_role("textbox", name="Edit"))
    edit_textbox = expect_visible(editor.get_by_role("textbox", name="Edit"), "edit textbox", timeout=10_000)
    edit_textbox.fill(edited_prompt)
    return stream_response_after(
        page,
        lambda: expect_visible(editor.get_by_role("button", name="Resend"), "edit-submit resend button").click(),
        r"/api/sessions/.+/messages$",
    )


def metadata_payloads(response: Response) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    body = response.text()  # lint: allow-e2e-stream-body-read - parses terminal SSE metadata
    for line in body.splitlines():
        if not line.startswith("data: "):
            continue
        raw_payload = line.removeprefix("data: ").strip()
        if raw_payload == "[DONE]":
            continue
        payload = json.loads(raw_payload)
        if payload.get("type") == "metadata":
            payloads.append(payload)
    assert payloads, f"stream metadata frame missing: body={body[-2000:]}"
    return payloads


def expect_stream_saved_proof(response: Response, expected_steps: set[PersistedMutationStepKind]) -> dict[str, Any]:
    metadata = metadata_payloads(response)[-1]
    raw_evidence_by_step: object = metadata.get("evidence_by_step")
    evidence_by_step = validate_json_object(raw_evidence_by_step)
    assert {step.value for step in expected_steps}.issubset(evidence_by_step.keys()), evidence_by_step
    assert isinstance(metadata.get("session_revision"), int), metadata
    return metadata


def expect_request_model(response: Response, expected_model: str) -> None:
    body = cast("dict[str, Any]", response.request.post_data_json)
    assert isinstance(body, dict), body
    assert body["model"] == expected_model


def expect_action_kind(response: Response, expected_action_kind: str) -> None:
    body = validate_json_object(response.request.post_data_json)
    raw_target: object = body.get("target")
    target = validate_json_object(raw_target) if raw_target is not None else None
    assert body.get("action_kind") == expected_action_kind or (
        isinstance(target, dict) and target.get("action_kind") == expected_action_kind
    ), body


def canonical_messages(page: Page, frontend_url: str, session_id: str) -> list[dict[str, Any]]:
    response = export_settled_session(page, frontend_url, UUID(session_id))
    assert response.ok, response.text()
    body = cast("dict[str, Any]", response.json())
    messages = body["messages"]
    return [validate_json_object(message) for message in validate_json_array(messages)]


def message_texts(messages: list[dict[str, Any]]) -> list[str]:
    texts: list[str] = []
    for message in messages:
        parts: object = message.get("parts")
        text_parts: list[str] = []
        for raw_part in validate_json_array(parts):
            part = validate_json_object(raw_part)
            if part.get("type") != "text":
                continue
            text = part.get("text")
            assert isinstance(text, str), part
            text_parts.append(text)
        texts.append("".join(text_parts))
    return texts


def expect_canonical_texts(page: Page, frontend_url: str, session_id: str, expected_texts: set[str]) -> None:
    deadline = time.monotonic() + 20
    last_texts: list[str] = []
    while time.monotonic() < deadline:
        last_texts = message_texts(canonical_messages(page, frontend_url, session_id))
        if expected_texts.issubset(set(last_texts)):
            return
        time.sleep(0.25)
    raise AssertionError(f"canonical text mismatch: expected={expected_texts} actual={last_texts}")


def expect_visible_after_reload(page: Page, frontend_url: str, session_id: str, texts: set[str]) -> None:
    page.reload()
    expect(page).to_have_url(re.compile(f"{re.escape(frontend_url)}/chat/{session_id}(?:\\?.*)?$"), timeout=20_000)
    for text in texts:
        expect_visible(message_list(page).get_by_text(text, exact=True), f"reloaded text {text!r}")


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_coarse_pointer_session_actions_use_reachable_overflow_menu(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """Touch-sized session actions remain available through the overflow menu."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "contextual-action coarse pointer")
    page.goto(f"{frontend_url}/chat/{session_id}")

    page.get_by_role("button", name="Open navigation", exact=True).click()
    row = page.get_by_test_id("chat-session-row").filter(has_text="contextual-action coarse pointer")
    expect_visible(row, "session row")
    actions = row.get_by_role("button", name="Actions", exact=True)
    expect_visible(actions, "session overflow actions")
    expect(actions).to_be_enabled()
    action_box = actions.bounding_box()
    assert action_box is not None
    assert action_box["width"] >= 44
    assert action_box["height"] >= 44
    actions.click()

    menu = page.get_by_role("menu")
    expect_visible(menu, "session actions menu")
    expect_visible(menu.get_by_role("menuitem", name="Edit title", exact=True), "edit title menu item")
    expect_visible(menu.get_by_role("menuitem", name="Delete session", exact=True), "delete session menu item")


@pytest.mark.e2e
def test_stream_backed_acceptance_send_uses_selected_model_and_survives_reload(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    "normal-send-terminal-saved-visible"
    "selected-model-stream-action-payload"
    provider = configured_e2e_openai_provider
    prompt = "t05 stream-backed send prompt"
    answer = "t05 stream-backed send answer"
    provider.set_script(prompt, [answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "stream-backed-action-acceptance-e2e send acceptance")
    goto_saved_chat(page, frontend_url, session_id, provider)

    response = send_message(page, prompt)
    expect_visible(message_list(page).get_by_text(prompt, exact=True), "sent user message")
    expect_visible(message_list(page).get_by_text(answer, exact=True), "streamed assistant message")
    expect_saved(page)

    expect_request_model(response, provider.wire_model_id)
    expect_action_kind(response, "send")
    expect_stream_saved_proof(
        response,
        {
            PersistedMutationStepKind.USER_MESSAGE_PERSIST,
            PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST,
        },
    )
    expect_canonical_texts(page, frontend_url, session_id, {prompt, answer})

    page.reload()
    expect_model_selected(page, provider.wire_model_id)
    expect_visible(message_list(page).get_by_text(prompt, exact=True), "reloaded user message")
    expect_visible(message_list(page).get_by_text(answer, exact=True), "reloaded assistant message")


@pytest.mark.e2e
def test_stream_backed_acceptance_continue_has_saved_canonical_state(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    "plain-continue-terminal-canonical-convergence"
    "selected-model-stream-action-payload"
    provider = configured_e2e_openai_provider
    prompt = "t05 action seed prompt"
    seed_answer = "t05 action seed answer"
    continued_answer = "t05 continued suffix"
    continued_full_answer = f"{seed_answer}{continued_answer}"
    provider.set_script(prompt, [seed_answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "stream-backed-action-acceptance-e2e continue acceptance")
    goto_saved_chat(page, frontend_url, session_id, provider)
    send_message(page, prompt)
    expect_visible(message_list(page).get_by_text(seed_answer, exact=True), "seed assistant message")
    expect_saved(page)

    provider.set_script(seed_answer, [continued_answer])
    continue_response = click_message_action(page, seed_answer, "Continue")
    expect_visible(message_list(page).get_by_text(continued_answer), "continued assistant message")
    expect_request_model(continue_response, provider.wire_model_id)
    expect_action_kind(continue_response, "continue")
    expect_stream_saved_proof(continue_response, {PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST})

    expect_saved(page)
    expect_canonical_texts(page, frontend_url, session_id, {prompt, continued_full_answer})
    expect_visible_after_reload(page, frontend_url, session_id, {prompt, continued_full_answer})


@pytest.mark.e2e
def test_stream_backed_acceptance_regenerate_and_resend_have_saved_canonical_state(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """stream-terminal-sibling-count-reload-parity"""
    "regenerate-terminal-saved-visible"
    "resend-terminal-saved-visible"
    "selected-model-stream-action-payload"
    provider = configured_e2e_openai_provider
    prompt = "t05 branch action prompt"
    seed_answer = "t05 branch seed answer"
    regenerated_answer = "t05 regenerated answer"
    resent_answer = "t05 resent answer"
    provider.set_script(prompt, [seed_answer])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(
        page, frontend_url, "stream-backed-action-acceptance-e2e branch action acceptance"
    )
    goto_saved_chat(page, frontend_url, session_id, provider)
    send_message(page, prompt)
    expect_visible(message_list(page).get_by_text(seed_answer, exact=True), "seed assistant message")
    expect_saved(page)

    provider.set_script(prompt, [regenerated_answer])
    regenerate_response = click_message_action(page, seed_answer, "Regenerate")
    expect_visible(message_list(page).get_by_text(regenerated_answer, exact=True), "regenerated assistant message")
    expect_request_model(regenerate_response, provider.wire_model_id)
    expect_action_kind(regenerate_response, "regenerate")
    expect_stream_saved_proof(regenerate_response, {PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST})

    provider.set_script(prompt, [resent_answer])
    resend_response = click_message_action(page, prompt, "Resend")
    expect_visible(message_list(page).get_by_text(resent_answer, exact=True), "resent assistant message")
    expect_request_model(resend_response, provider.wire_model_id)
    expect_action_kind(resend_response, "resend")
    expect_stream_saved_proof(
        resend_response,
        {
            PersistedMutationStepKind.USER_MESSAGE_PERSIST,
            PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST,
        },
    )

    expect_saved(page)
    expect_canonical_texts(page, frontend_url, session_id, {prompt, seed_answer, regenerated_answer, resent_answer})
    expect_visible_after_reload(page, frontend_url, session_id, {prompt, resent_answer})


@pytest.mark.e2e
def test_stream_backed_acceptance_edit_submit_and_stop_commit_partial_survive_reload(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    "stop-partial-terminal-saved-visible"
    "user-edit-submit-terminal-visible"
    "selected-model-stream-action-payload"
    provider = configured_e2e_openai_provider
    original_prompt = "t05 edit original prompt"
    original_answer = "t05 edit original answer"
    edited_prompt = "t05 edit edited prompt"
    edited_answer = "t05 edit edited answer"
    stop_prompt = "t05 stop prompt"
    partial_answer = "t05 stopped partial"
    provider.set_script(original_prompt, [original_answer])
    provider.set_script(edited_prompt, [edited_answer])
    stop_gate = script_gate
    provider.set_script(stop_prompt, [partial_answer, stop_gate, " ignored tail"])

    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "stream-backed-action-acceptance-e2e edit stop acceptance")
    goto_saved_chat(page, frontend_url, session_id, provider)
    send_message(page, original_prompt)
    expect_visible(message_list(page).get_by_text(original_answer, exact=True), "original assistant message")
    expect_saved(page)

    edit_response = edit_and_submit(page, original_prompt, edited_prompt)
    expect_visible(message_list(page).get_by_text(edited_prompt, exact=True), "edited user message")
    expect_visible(message_list(page).get_by_text(edited_answer, exact=True), "edited assistant message")
    expect_request_model(edit_response, provider.wire_model_id)
    expect_action_kind(edit_response, "edit-submit")
    expect_stream_saved_proof(
        edit_response,
        {
            PersistedMutationStepKind.USER_MESSAGE_PERSIST,
            PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST,
        },
    )
    # The Playwright response body can finish before the page has completed the
    # edit-submit terminal path and applied its saved-state outcome. Wait for the
    # UI proof before admitting the next stream so this action cannot race the
    # previous stream's cleanup/reconciliation work.
    expect_saved(page)

    start_message_stream(page, stop_prompt)
    expect_visible(message_list(page).get_by_text(partial_answer, exact=True), "stream partial before stop")
    with page.expect_response(
        lambda response: (
            response.request.method == "POST"
            and re.search(r"/api/sessions/.+/messages/.+/stop$", response.url) is not None
        ),
        timeout=10_000,
    ) as stop_response_info:
        expect_visible(page.locator('button[title="Stop"]'), "stop button").click()
    stop_response = stop_response_info.value
    assert stop_response.ok, f"stop API failed: {stop_response.status} {stop_response.text()}"
    stop_body = stop_response.json()
    assert stop_body["status"] == "terminal-complete"
    assert stop_body["terminal_result"]["partial"] is True
    # Stop beat the stream's natural completion because the mock held the tail
    # chunk on stop_gate. Release it before waiting for any stream cleanup so a
    # failed or slow stop cannot leave the provider handler blocked forever.
    stop_gate.release()
    expect_saved(page)

    expect_canonical_texts(page, frontend_url, session_id, {edited_prompt, edited_answer, stop_prompt, partial_answer})
    expect_visible_after_reload(
        page, frontend_url, session_id, {edited_prompt, edited_answer, stop_prompt, partial_answer}
    )
