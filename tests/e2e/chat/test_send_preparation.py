"""Browser acceptance for canceling a pending chat send preparation."""

from __future__ import annotations

import re
from uuid import UUID, uuid4

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import export_settled_session, get_page_csrf_headers, login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate

WORKFLOW_PROMPT = "Hold this send until preparation is canceled."


def create_saved_session(page: Page, frontend_url: str, title: str) -> str:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    return response.json()["session"]["id"]


def create_preparation_workflow(page: Page, frontend_url: str) -> tuple[str, str]:
    workflow_id = str(uuid4())
    workflow_name = f"Send preparation browser check {workflow_id}"
    response = page.request.post(
        f"{frontend_url}/api/workflows",
        headers=get_page_csrf_headers(page),
        data={
            "workflow": {
                "schema_version": 4,
                "id": workflow_id,
                "name": workflow_name,
                "enabled": True,
                "events": [
                    {
                        "id": "prepare-send",
                        "trigger": "trigger.chat.user_message_submitted",
                        "steps": [
                            {
                                "id": "request-context",
                                "type": "step.set.request_context",
                                "params": {
                                    "request_messages": [
                                        {
                                            "role": "user",
                                            "text_content": WORKFLOW_PROMPT,
                                            "parts": [{"type": "text", "text": WORKFLOW_PROMPT}],
                                        }
                                    ]
                                },
                            },
                            {
                                "id": "hold-preparation",
                                "type": "step.run.llm_task",
                                "params": {
                                    "model": "{{event.chat.selected_model}}",
                                    "prompt_template": WORKFLOW_PROMPT,
                                },
                            },
                        ],
                    }
                ],
            }
        },
    )
    assert response.status == 201, response.text()
    return workflow_id, workflow_name


@pytest.mark.e2e
def test_canceling_send_preparation_preserves_new_draft_and_allows_next_send(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    """A held preparation can be canceled before retrying from the composer."""
    provider = configured_e2e_openai_provider
    preparation_gate = script_gate
    login_as_user(page, frontend_url, worker_test_user_credentials)
    workflow_id, workflow_name = create_preparation_workflow(page, frontend_url)
    session_id = create_saved_session(page, frontend_url, "send preparation cancel browser acceptance")
    page.goto(f"{frontend_url}/chat/{session_id}?model={provider.wire_model_id}")
    expect(page.get_by_text(workflow_name, exact=True)).to_be_visible()

    input_box = page.get_by_test_id("chat-input")
    send_button = page.get_by_test_id("chat-send-button")
    cancel_button = page.get_by_test_id("chat-cancel-preparation-button")
    cancelled_prompt = "cancel this preparation"
    retry_prompt = "retry from the preserved draft"
    answer = "retry stream completed"
    stream_requests: list[str] = []
    page.on(
        "request",
        lambda request: (
            stream_requests.append(request.url)
            if request.method == "POST" and re.search(r"/api/sessions/.+/messages$", request.url)
            else None
        ),
    )

    try:
        input_box.fill(cancelled_prompt)
        provider.set_next_completion_gate(preparation_gate)
        send_button.click()
        if not preparation_gate.wait_until_blocked():
            page.get_by_role("tab", name="Log").click()
            log_panel = page.get_by_role("tabpanel", name="Log")
            trace_label = log_panel.get_by_text("hold-preparation[0]", exact=True)
            trace_label.locator("xpath=../..").click()
            log_text = log_panel.inner_text()
            raise AssertionError(f"preparation workflow did not reach the provider barrier; activity log: {log_text}")
        preparation_status = page.get_by_text("Preparing message...", exact=True)
        expect(preparation_status).to_be_visible()
        expect(cancel_button).to_be_visible()

        input_box.fill(retry_prompt)
        cancel_button.click()
        expect(preparation_status).to_have_count(0)
        expect(page.get_by_text(cancelled_prompt, exact=True)).to_have_count(0)
        expect(input_box).to_have_value(retry_prompt)
        assert stream_requests == []

        exported = export_settled_session(page, frontend_url, UUID(session_id))
        assert exported.ok, exported.text()
        assert exported.json()["messages"] == []

        preparation_gate.release()
        provider.set_script(retry_prompt, [answer])
        with page.expect_response(
            lambda response: (
                response.request.method == "POST" and re.search(r"/api/sessions/.+/messages$", response.url) is not None
            ),
            timeout=20_000,
        ) as stream_response_info:
            send_button.click()
        stream_response = stream_response_info.value
        assert stream_response.status == 200, stream_response.text()
        expect(page.get_by_test_id("message-list-viewport").get_by_text(retry_prompt, exact=True)).to_be_visible()
        expect(page.get_by_test_id("message-list-viewport").get_by_text(answer, exact=True)).to_be_visible()
        assert page.get_by_role("alert").count() == 0
    finally:
        preparation_gate.release()
        workflows_response = page.request.get(
            f"{frontend_url}/api/workflows",
            headers=get_page_csrf_headers(page),
        )
        assert workflows_response.ok, workflows_response.text()
        revision = next(
            item["updated_at"]
            for item in workflows_response.json()["workflows"]
            if item["workflow"]["id"] == workflow_id
        )
        delete_response = page.request.delete(
            f"{frontend_url}/api/workflows/{workflow_id}",
            headers=get_page_csrf_headers(page),
            data={"expected_updated_at": revision},
        )
        assert delete_response.ok, delete_response.text()
