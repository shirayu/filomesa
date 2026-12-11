"""Workflow API response schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.errors.codes import ErrorCode, WorkflowControl
from filomesa.domain.value_objects.identifiers import (
    SessionId,
    WorkflowEventId,
    WorkflowId,
    WorkflowRunId,
    WorkflowStepId,
)
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionId,
    WorkflowExecutionCursor,
    WorkflowExecutionStatus,
)


def _default_invalid_workflows() -> list[InvalidUserWorkflowResponse]:
    return []


def _default_step_records() -> list[WorkflowExecutionStepRecordResponse]:
    return []


class UserWorkflowResponse(BaseModel):
    """Workflow payload returned by API."""

    workflow: WorkflowDefinition
    created_at: datetime | None = None
    updated_at: datetime


class InvalidUserWorkflowResponse(BaseModel):
    """Stored workflow metadata returned when payload parsing fails."""

    id: WorkflowId
    enabled: bool
    error_code: ErrorCode
    reason: str
    raw_workflow_json: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ListUserWorkflowsResponse(BaseModel):
    """Response schema for listing workflows."""

    workflows: list[UserWorkflowResponse]
    invalid_workflows: list[InvalidUserWorkflowResponse] = Field(default_factory=_default_invalid_workflows)


class DeleteUserWorkflowResponse(BaseModel):
    """Response schema for deleting a workflow."""

    success: bool


class WorkflowExecutionRecordResponse(BaseModel):
    """Workflow execution history record returned by API."""

    model_config = ConfigDict(extra="forbid")

    execution_id: ExecutionId
    session_id: SessionId
    run_id: WorkflowRunId
    workflow_id: WorkflowId
    event_id: WorkflowEventId
    trigger: WorkflowTriggerType
    emission_index: int = Field(ge=0)
    status: WorkflowExecutionStatus
    started_at: datetime
    ended_at: datetime | None = None
    error_code: ErrorCode | None = None
    summary: JsonObject | None = None


class WorkflowExecutionStepRecordResponse(BaseModel):
    """Workflow execution step history record returned by API."""

    model_config = ConfigDict(extra="forbid")

    execution_id: ExecutionId
    step_index: int = Field(ge=0)
    step_id: WorkflowStepId | None = None
    step_type: WorkflowStepType
    control: WorkflowControl
    started_at: datetime
    ended_at: datetime | None = None
    error_code: ErrorCode | None = None


class WorkflowExecutionLogEntryResponse(BaseModel):
    """Workflow execution history row with child steps."""

    model_config = ConfigDict(extra="forbid")

    execution_record: WorkflowExecutionRecordResponse
    step_records: list[WorkflowExecutionStepRecordResponse] = Field(default_factory=_default_step_records)


class ListWorkflowExecutionLogsResponse(BaseModel):
    """Response schema for listing workflow execution history."""

    model_config = ConfigDict(extra="forbid")

    entries: list[WorkflowExecutionLogEntryResponse]
    next_cursor: WorkflowExecutionCursor | None = None


class AppendWorkflowExecutionResponse(BaseModel):
    """Response schema for appending a workflow execution history record."""

    model_config = ConfigDict(extra="forbid")

    persisted: bool
