"""Browser acceptance for saving, running, and reading back a chat workflow."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from playwright.sync_api import Page, expect
from pydantic import TypeAdapter

from filomesa.presentation.schemas.responses.workflow import (
    ListUserWorkflowsResponse,
    ListWorkflowExecutionLogsResponse,
)
from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider
from tests.factories import validate_json_object

WORKFLOW_PROMPT = "Run the saved workflow from this chat journey."
WORKFLOW_ANSWER = "The deterministic chat reply completed."


def _create_saved_session(page: Page, frontend_url: str, headers: dict[str, str]) -> str:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=headers,
        data={"session_title": "workflow save and execution browser journey", "messages": []},
    )
    assert response.ok, response.text()
    return response.json()["session"]["id"]


def _delete_saved_session(page: Page, frontend_url: str, session_id: str, headers: dict[str, str]) -> None:
    metadata_response = page.request.get(
        f"{frontend_url}/api/sessions/{session_id}/metadata",
        headers=headers,
    )
    assert metadata_response.ok, metadata_response.text()
    revision = metadata_response.json()["revision"]
    response = page.request.delete(
        f"{frontend_url}/api/sessions/{session_id}",
        params={"expected_revision": revision},
        headers=headers,
    )
    assert response.ok, response.text()


def _delete_workflow(page: Page, frontend_url: str, workflow_id: str, headers: dict[str, str]) -> None:
    workflows_response = page.request.get(f"{frontend_url}/api/workflows", headers=headers)
    assert workflows_response.ok, workflows_response.text()
    revision = next(
        item["updated_at"] for item in workflows_response.json()["workflows"] if item["workflow"]["id"] == workflow_id
    )
    response = page.request.delete(
        f"{frontend_url}/api/workflows/{workflow_id}",
        headers=headers,
        data={"expected_updated_at": revision},
    )
    assert response.ok, response.text()


def _load_workflow_fixture(workflow_id: str, workflow_name: str) -> dict[str, object]:
    fixture_path = Path(__file__).parents[3] / "examples/workflow/ui/user-message-submitted-notice.json"
    workflow = json.loads(fixture_path.read_text(encoding="utf-8"))
    workflow.pop("preset_id")
    workflow.pop("version")
    workflow.pop("update_note")
    workflow["id"] = workflow_id
    workflow["name"] = workflow_name
    workflow["enabled"] = True
    return workflow


def _read_execution_for_session(
    page: Page,
    frontend_url: str,
    session_id: str,
    workflow_id: str,
    headers: dict[str, str],
) -> ListWorkflowExecutionLogsResponse:
    response = page.request.get(
        f"{frontend_url}/api/workflows/executions",
        params={"session_id": session_id, "limit": 20},
        headers=headers,
    )
    assert response.ok, response.text()
    result = TypeAdapter(ListWorkflowExecutionLogsResponse).validate_python(response.json())
    return ListWorkflowExecutionLogsResponse(
        entries=[entry for entry in result.entries if str(entry.execution_record.workflow_id) == workflow_id],
        next_cursor=result.next_cursor,
    )


@pytest.mark.e2e
def test_saved_chat_workflow_runs_and_appears_in_execution_history(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A workflow saved in the editor runs from chat and is shown as persisted history."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    csrf_headers = get_page_csrf_headers(page)
    workflow_id = str(uuid4())
    workflow_name = f"Workflow journey {workflow_id}"
    session_id: str | None = None
    workflow_saved = False
    provider = configured_e2e_openai_provider

    try:
        session_id = _create_saved_session(page, frontend_url, csrf_headers)
        page.goto(f"{frontend_url}/chat/{session_id}?model={provider.wire_model_id}")
        model_selector = page.get_by_test_id("model-select-trigger")
        expect(model_selector).to_contain_text(provider.wire_model_id, timeout=10_000)
        assert model_selector.inner_text() == provider.wire_model_id

        parameters_panel = page.get_by_test_id("chat-parameters-panel")
        if parameters_panel.get_attribute("data-parameters-panel-state") == "rail":
            page.get_by_test_id("chat-parameters-open-trigger").hover()
            expect(page.get_by_test_id("chat-parameters-expanded")).to_be_visible()
            page.get_by_role("button", name="Pin tools panel", exact=True).click()

        new_workflow = page.get_by_role("button", name="New", exact=True)
        expect(new_workflow).to_be_visible()
        new_workflow.click()
        editor_dialog = page.get_by_role("dialog")
        expect(editor_dialog).to_be_visible()
        editor_dialog.get_by_role("tab", name="JSON", exact=True).click()
        workflow_json_editor = editor_dialog.get_by_test_id("workflow-json-editor").locator(
            ".cm-content[contenteditable='true']"
        )
        workflow_json_editor.fill(json.dumps(_load_workflow_fixture(workflow_id, workflow_name)))

        with page.expect_response(
            lambda response: response.request.method == "POST" and response.url.endswith("/api/workflows")
        ) as save_response_info:
            editor_dialog.get_by_test_id("save-workflow-button").click()
        save_response = save_response_info.value
        assert save_response.status == 201, save_response.text()
        workflow_saved = True

        saved_workflows_response = page.request.get(
            f"{frontend_url}/api/workflows",
            headers=csrf_headers,
        )
        assert saved_workflows_response.ok, saved_workflows_response.text()
        saved_workflows = TypeAdapter(ListUserWorkflowsResponse).validate_python(saved_workflows_response.json())
        saved_workflow = next(
            item.workflow for item in saved_workflows.workflows if str(item.workflow.id) == workflow_id
        )
        assert saved_workflow.enabled is True
        assert saved_workflow.events[0].trigger == "trigger.chat.user_message_submitted"
        assert saved_workflow.events[0].steps[0].type == "step.notify.user"

        provider.set_script(WORKFLOW_PROMPT, [WORKFLOW_ANSWER])
        input_box = page.get_by_test_id("chat-input")
        input_box.fill(WORKFLOW_PROMPT)
        with page.expect_response(
            lambda response: (
                response.request.method == "POST"
                and "/api/sessions/" in response.url
                and response.url.endswith("/messages")
            ),
            timeout=30_000,
        ) as chat_response_info:
            page.get_by_test_id("chat-send-button").click()
        chat_response = chat_response_info.value
        assert chat_response.status == 200, chat_response.text()
        chat_request = validate_json_object(chat_response.request.post_data_json)
        assert chat_request["model"] == provider.wire_model_id
        expect(page.get_by_test_id("message-list-viewport").get_by_text(WORKFLOW_PROMPT, exact=True)).to_be_visible()
        expect(page.get_by_test_id("message-list-viewport").get_by_text(WORKFLOW_ANSWER, exact=True)).to_be_visible()

        page.get_by_role("tab", name="Log", exact=True).click()
        save_execution_button = page.get_by_role("button", name="Save execution history", exact=True)
        expect(save_execution_button).to_be_visible()
        with page.expect_response(
            lambda response: response.request.method == "POST" and response.url.endswith("/api/workflows/executions")
        ) as save_execution_response_info:
            save_execution_button.click()
        save_execution_response = save_execution_response_info.value
        assert save_execution_response.status == 201, save_execution_response.text()

        execution_history = _read_execution_for_session(page, frontend_url, session_id, workflow_id, csrf_headers)
        assert len(execution_history.entries) == 1, "the chat trigger did not persist a workflow execution"
        execution_entry = execution_history.entries[0]
        execution_record = execution_entry.execution_record
        assert str(execution_record.session_id) == session_id
        assert execution_record.status == "completed"
        assert execution_record.trigger == "trigger.chat.user_message_submitted"
        assert execution_entry.step_records[0].step_type == "step.notify.user"

        page.goto(f"{frontend_url}/chat/{session_id}")
        parameters_panel = page.get_by_test_id("chat-parameters-panel")
        if parameters_panel.get_attribute("data-parameters-panel-state") == "rail":
            page.get_by_test_id("chat-parameters-open-trigger").hover()
            expect(page.get_by_test_id("chat-parameters-expanded")).to_be_visible()
            page.get_by_role("button", name="Pin tools panel", exact=True).click()

        execution_tab = page.get_by_role("tab", name="Execution", exact=True)
        execution_tab.click()
        expect(execution_tab).to_have_attribute("aria-selected", "true")
        execution_row = page.get_by_test_id("virtua-workflow-row").filter(has_text=workflow_id)
        expect(execution_row).to_be_visible()
        expect(execution_row.get_by_text(workflow_id, exact=True)).to_be_visible()
        expect(execution_row.get_by_text("Completed", exact=True)).to_be_visible()
    finally:
        cleanup_errors: list[Exception] = []
        if workflow_saved:
            try:
                _delete_workflow(page, frontend_url, workflow_id, csrf_headers)
            except Exception as error:  # pragma: no cover - exercised only on cleanup failure
                cleanup_errors.append(error)
        if session_id is not None:
            try:
                _delete_saved_session(page, frontend_url, session_id, csrf_headers)
            except Exception as error:  # pragma: no cover - exercised only on cleanup failure
                cleanup_errors.append(error)
        if cleanup_errors:
            raise AssertionError(f"browser journey cleanup failed: {cleanup_errors}") from cleanup_errors[0]
