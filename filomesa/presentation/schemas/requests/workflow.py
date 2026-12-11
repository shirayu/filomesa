"""Workflow API request schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import SessionId, WorkflowId, WorkflowPresetId, WorkflowRunId
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_definition_models import WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)


def _default_step_records() -> list[WorkflowExecutionStepRecord]:
    return []


class CreateUserWorkflowRequest(BaseModel):
    """Request schema for creating a workflow."""

    model_config = ConfigDict(extra="forbid")

    workflow: WorkflowDefinition = Field(description="Workflow definition payload")


class UpdateUserWorkflowRequest(BaseModel):
    """Request schema for updating a workflow."""

    model_config = ConfigDict(extra="forbid")

    workflow: WorkflowDefinition = Field(description="Workflow definition payload")
    expected_updated_at: datetime = Field(description="Revision token from the workflow response")


class SetUserWorkflowEnabledRequest(BaseModel):
    """Request schema for toggling workflow enabled state."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(description="Desired enabled state")
    expected_updated_at: datetime = Field(description="Revision token from the workflow response")


class DeleteUserWorkflowRequest(BaseModel):
    """Request schema for deleting a workflow at a known revision."""

    model_config = ConfigDict(extra="forbid")

    expected_updated_at: datetime = Field(description="Revision token from the workflow response")


class UpdateWorkflowPresetRequest(BaseModel):
    """Request schema for updating one installed preset workflow."""

    model_config = ConfigDict(extra="forbid")

    preset_id: WorkflowPresetId
    workflow_id: WorkflowId
    expected_updated_at: datetime
    confirmed_fingerprint: str | None = Field(default=None)


class ListWorkflowExecutionLogsRequest(BaseModel):
    """Request schema for listing workflow execution history."""

    model_config = ConfigDict(extra="forbid")

    session_id: SessionId | None = Field(default=None, description="Filter by persisted chat session id")
    run_id: WorkflowRunId | None = Field(default=None, description="Filter by workflow run id")
    workflow_id: WorkflowId | None = Field(default=None, description="Filter by workflow id")
    trigger: WorkflowTriggerType | None = Field(default=None, description="Filter by workflow trigger")
    emission_index: int | None = Field(default=None, ge=0, description="Filter by emission index")
    status: WorkflowExecutionStatus | None = Field(default=None, description="Filter by execution status")
    limit: int | None = Field(default=None, ge=1, le=200, description="Maximum rows to return")
    cursor: WorkflowExecutionCursor | None = Field(default=None, description="Keyset pagination cursor")


class AppendWorkflowExecutionRequest(BaseModel):
    """Request schema for appending one workflow execution history record."""

    model_config = ConfigDict(extra="forbid")

    execution_record: WorkflowExecutionRecord = Field(description="Workflow execution history record to append")
    step_records: list[WorkflowExecutionStepRecord] = Field(
        default_factory=_default_step_records,
        description="Step records belonging to the execution",
    )
