"""Tests for workflow execution history contract models."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.value_objects.workflow_definition import (
    ActionOwnedWorkflowExecutionAppend,
    ExecutionLogQuery,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)


def _timestamp() -> datetime:
    return datetime(2026, 4, 27, 12, 0, tzinfo=UTC)


def test_workflow_execution_record_accepts_minimal_valid_payload() -> None:
    record = WorkflowExecutionRecord.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-4000-8000-000000000001",
            "event_id": "on_stream_finished",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 0,
            "status": "completed",
            "started_at": _timestamp(),
            "ended_at": _timestamp(),
            "summary": {"step_count": 2, "outcome": "continue"},
        }
    )

    assert record.status == "completed"
    assert record.emission_index == 0
    assert record.summary == {"step_count": 2, "outcome": "continue"}


def test_workflow_execution_record_rejects_negative_emission_index() -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": -1,
                "status": "completed",
                "started_at": _timestamp(),
            }
        )


def test_workflow_execution_record_rejects_started_with_ended_at() -> None:
    with pytest.raises(ValidationError, match="started execution must not set ended_at"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": 0,
                "status": "started",
                "started_at": _timestamp(),
                "ended_at": _timestamp(),
            }
        )


def test_workflow_execution_record_accepts_started_with_explicit_null_ended_at() -> None:
    record = WorkflowExecutionRecord.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-4000-8000-000000000001",
            "event_id": "on_stream_finished",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 0,
            "status": "started",
            "started_at": _timestamp(),
            "ended_at": None,
        }
    )

    assert record.status == "started"
    assert record.ended_at is None


def test_workflow_execution_record_rejects_failed_without_error_code() -> None:
    with pytest.raises(ValidationError, match="failed execution must set error_code"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": 0,
                "status": "failed",
                "started_at": _timestamp(),
                "ended_at": _timestamp(),
            }
        )


def test_workflow_execution_record_accepts_known_error_code() -> None:
    record = WorkflowExecutionRecord.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-4000-8000-000000000001",
            "event_id": "on_stream_finished",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 0,
            "status": "failed",
            "started_at": _timestamp(),
            "ended_at": _timestamp(),
            "error_code": ServerErrorCode.INTERNAL_ERROR.value,
        }
    )

    assert record.error_code == ServerErrorCode.INTERNAL_ERROR


def test_workflow_execution_record_round_trips_as_json_contract() -> None:
    record = WorkflowExecutionRecord.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-4000-8000-000000000001",
            "event_id": "on_stream_finished",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 2,
            "status": "failed",
            "started_at": _timestamp(),
            "ended_at": _timestamp(),
            "error_code": ServerErrorCode.INTERNAL_ERROR.value,
            "summary": {"step_count": 2, "outcome": "fail"},
        }
    )

    dumped = record.model_dump(mode="json")
    reloaded = WorkflowExecutionRecord.model_validate(dumped)

    assert dumped["trigger"] == "trigger.chat.stream_finished"
    assert dumped["status"] == "failed"
    assert dumped["error_code"] == "error.server.internalError"
    assert reloaded == record


def test_workflow_execution_record_rejects_unknown_error_code() -> None:
    with pytest.raises(ValidationError, match="error_code"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": 0,
                "status": "failed",
                "started_at": _timestamp(),
                "ended_at": _timestamp(),
                "error_code": "totally.invalid",
            }
        )


def test_workflow_execution_record_rejects_completed_without_ended_at() -> None:
    with pytest.raises(ValidationError, match="completed execution must set ended_at"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": 0,
                "status": "completed",
                "started_at": _timestamp(),
            }
        )


def test_workflow_execution_record_rejects_naive_started_at() -> None:
    with pytest.raises(ValidationError, match="timezone-aware UTC datetimes"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": 0,
                "status": "started",
                "started_at": datetime(2026, 4, 27, 12, 0),
            }
        )


def test_workflow_execution_record_rejects_non_utc_ended_at() -> None:
    with pytest.raises(ValidationError, match="execution timestamps must use UTC"):
        WorkflowExecutionRecord.model_validate(
            {
                "execution_id": "exec-1",
                "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
                "run_id": "run-1",
                "workflow_id": "00000000-0000-4000-8000-000000000001",
                "event_id": "on_stream_finished",
                "trigger": "trigger.chat.stream_finished",
                "emission_index": 0,
                "status": "completed",
                "started_at": _timestamp(),
                "ended_at": datetime(2026, 4, 27, 21, 0, tzinfo=timezone(timedelta(hours=9))),
            }
        )


def test_workflow_execution_step_record_uses_existing_step_and_control_contracts() -> None:
    step_record = WorkflowExecutionStepRecord.model_validate(
        {
            "execution_id": "exec-1",
            "step_index": 1,
            "step_id": "pause-1",
            "step_type": "step.control.pause_generation",
            "control": "continue",
            "started_at": _timestamp(),
            "ended_at": None,
        }
    )

    assert step_record.step_type == "step.control.pause_generation"
    assert step_record.control == "continue"


def test_workflow_execution_step_record_rejects_fail_without_error_code() -> None:
    with pytest.raises(ValidationError, match="failed step must set error_code"):
        WorkflowExecutionStepRecord.model_validate(
            {
                "execution_id": "exec-1",
                "step_index": 1,
                "step_id": "pause-1",
                "step_type": "step.control.pause_generation",
                "control": "fail",
                "started_at": _timestamp(),
            }
        )


def test_workflow_execution_step_record_accepts_known_error_code() -> None:
    step_record = WorkflowExecutionStepRecord.model_validate(
        {
            "execution_id": "exec-1",
            "step_index": 1,
            "step_id": "pause-1",
            "step_type": "step.control.pause_generation",
            "control": "fail",
            "started_at": _timestamp(),
            "ended_at": _timestamp(),
            "error_code": ServerErrorCode.INTERNAL_ERROR.value,
        }
    )

    assert step_record.error_code == ServerErrorCode.INTERNAL_ERROR


def test_workflow_execution_step_record_rejects_unknown_error_code() -> None:
    with pytest.raises(ValidationError, match="error_code"):
        WorkflowExecutionStepRecord.model_validate(
            {
                "execution_id": "exec-1",
                "step_index": 1,
                "step_id": "pause-1",
                "step_type": "step.control.pause_generation",
                "control": "fail",
                "started_at": _timestamp(),
                "ended_at": _timestamp(),
                "error_code": "totally.invalid",
            }
        )


def test_workflow_execution_step_record_rejects_naive_started_at() -> None:
    with pytest.raises(ValidationError, match="timezone-aware UTC datetimes"):
        WorkflowExecutionStepRecord.model_validate(
            {
                "execution_id": "exec-1",
                "step_index": 1,
                "step_id": "pause-1",
                "step_type": "step.control.pause_generation",
                "control": "continue",
                "started_at": datetime(2026, 4, 27, 12, 0),
            }
        )


def test_workflow_execution_step_record_rejects_non_utc_ended_at() -> None:
    with pytest.raises(ValidationError, match="step timestamps must use UTC"):
        WorkflowExecutionStepRecord.model_validate(
            {
                "execution_id": "exec-1",
                "step_index": 1,
                "step_id": "pause-1",
                "step_type": "step.control.pause_generation",
                "control": "continue",
                "started_at": _timestamp(),
                "ended_at": datetime(2026, 4, 27, 21, 0, tzinfo=timezone(timedelta(hours=9))),
            }
        )


def test_action_owned_workflow_execution_append_rejects_unbound_or_mismatched_payload() -> None:
    execution = WorkflowExecutionRecord.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-4000-8000-000000000001",
            "event_id": "on_stream_finished",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 0,
            "status": "completed",
            "started_at": _timestamp(),
            "ended_at": _timestamp(),
        }
    )

    with pytest.raises(ValidationError, match="step execution_id must match parent execution_id"):
        ActionOwnedWorkflowExecutionAppend.model_validate(
            {
                "action_id": "00000000-0000-4000-8000-000000000010",
                "owner_id": "00000000-0000-4000-8000-000000000011",
                "fence": 1,
                "opened_revision": 2,
                "lease_deadline": _timestamp(),
                "write_epoch_id": "00000000-0000-4000-8000-000000000012",
                "execution_record": execution.model_dump(),
                "step_records": [
                    {
                        "execution_id": "other-exec",
                        "step_index": 0,
                        "step_type": "step.notify.user",
                        "control": "continue",
                        "started_at": _timestamp(),
                    }
                ],
            }
        )


def test_action_owned_workflow_execution_append_requires_utc_lease_deadline() -> None:
    execution = WorkflowExecutionRecord.model_validate(
        {
            "execution_id": "exec-1",
            "session_id": "01967937-4a6e-7f4a-95f4-cb564ad0d6a1",
            "run_id": "run-1",
            "workflow_id": "00000000-0000-4000-8000-000000000001",
            "event_id": "on_stream_finished",
            "trigger": "trigger.chat.stream_finished",
            "emission_index": 0,
            "status": "completed",
            "started_at": _timestamp(),
            "ended_at": _timestamp(),
        }
    )

    with pytest.raises(ValidationError, match="lease_deadline must be timezone-aware UTC datetime"):
        ActionOwnedWorkflowExecutionAppend.model_validate(
            {
                "action_id": "00000000-0000-4000-8000-000000000010",
                "owner_id": "00000000-0000-4000-8000-000000000011",
                "fence": 1,
                "opened_revision": 2,
                "lease_deadline": datetime(2026, 4, 27, 12, 0),
                "write_epoch_id": "00000000-0000-4000-8000-000000000012",
                "execution_record": execution.model_dump(),
                "step_records": [],
            }
        )


def test_execution_log_query_enforces_limit_bounds() -> None:
    with pytest.raises(ValidationError, match="less than or equal to 200"):
        ExecutionLogQuery.model_validate({"limit": 201})

    query = ExecutionLogQuery.model_validate({"limit": 200, "status": "failed"})

    assert query.limit == 200
    assert query.status == "failed"
