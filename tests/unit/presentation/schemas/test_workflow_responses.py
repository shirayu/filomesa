"""Tests for workflow response schemas."""

import uuid

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.presentation.schemas.responses.workflow import (
    InvalidUserWorkflowResponse,
    ListUserWorkflowsResponse,
    WorkflowExecutionLogEntryResponse,
    WorkflowExecutionRecordResponse,
)


def test_list_user_workflows_response_default_invalid_workflows_isolation() -> None:
    response1 = ListUserWorkflowsResponse(workflows=[])
    response2 = ListUserWorkflowsResponse(workflows=[])

    response1.invalid_workflows.append(
        InvalidUserWorkflowResponse(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            enabled=False,
            error_code=ValidationErrorCode.FIELD_INVALID,
            reason="invalid",
            raw_workflow_json="{}",
        )
    )

    assert len(response1.invalid_workflows) == 1
    assert response2.invalid_workflows == []


def test_workflow_execution_log_entry_response_default_step_records() -> None:
    execution = WorkflowExecutionRecordResponse.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "00000000-0000-0000-0000-000000000001",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-0000-0000-000000000002",
            "event_id": "evt-1",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 0,
            "status": "completed",
            "started_at": "2026-01-01T00:00:00+00:00",
        }
    )

    response = WorkflowExecutionLogEntryResponse(execution_record=execution)

    assert response.step_records == []
