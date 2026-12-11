"""Workflow execution history contract models."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from filomesa.domain.errors.codes import ErrorCode, WorkflowControl
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    ExecutionId,
    SessionId,
    SessionRevision,
    WorkflowEventId,
    WorkflowId,
    WorkflowRunId,
    WorkflowStepId,
    WriteEpochId,
)
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType

WorkflowExecutionCursor = Annotated[str, Field(min_length=1, description="Workflow execution query cursor")]


class WorkflowExecutionStatus(StrEnum):
    """Workflow execution status vocabulary."""

    STARTED = "started"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


class WorkflowExecutionRecord(BaseModel):
    """Execution history record for one workflow event execution."""

    model_config = ConfigDict(frozen=True, extra="forbid")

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

    @field_validator("started_at", "ended_at")
    @classmethod
    def validate_utc_datetime(cls, value: datetime | None) -> datetime | None:
        """Require UTC-aware datetimes for persisted execution timestamps."""
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("execution timestamps must be timezone-aware UTC datetimes")
        if value.utcoffset() != timedelta(0):
            raise ValueError("execution timestamps must use UTC")
        return value

    @model_validator(mode="after")
    def validate_status_consistency(self) -> Self:
        """Validate state-dependent execution history fields."""
        if self.status == WorkflowExecutionStatus.STARTED:
            if self.ended_at is not None:
                raise ValueError("started execution must not set ended_at")
            return self

        if (
            self.status
            in {
                WorkflowExecutionStatus.COMPLETED,
                WorkflowExecutionStatus.FAILED,
                WorkflowExecutionStatus.STOPPED,
            }
            and self.ended_at is None
        ):
            raise ValueError(f"{self.status.value} execution must set ended_at")

        if self.status == WorkflowExecutionStatus.FAILED and self.error_code is None:
            raise ValueError("failed execution must set error_code")

        return self


class WorkflowExecutionStepRecord(BaseModel):
    """Executed step record belonging to a workflow execution."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    execution_id: ExecutionId
    step_index: int = Field(ge=0)
    step_id: WorkflowStepId | None = None
    step_type: WorkflowStepType
    control: WorkflowControl
    started_at: datetime
    ended_at: datetime | None = None
    error_code: ErrorCode | None = None

    @field_validator("started_at", "ended_at")
    @classmethod
    def validate_utc_datetime(cls, value: datetime | None) -> datetime | None:
        """Require UTC-aware datetimes for persisted step timestamps."""
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("step timestamps must be timezone-aware UTC datetimes")
        if value.utcoffset() != timedelta(0):
            raise ValueError("step timestamps must use UTC")
        return value

    @model_validator(mode="after")
    def validate_control_consistency(self) -> Self:
        """Validate control-dependent step history fields."""
        if self.control == WorkflowControl.FAIL and self.error_code is None:
            raise ValueError("failed step must set error_code")
        return self


def _default_step_records() -> list[WorkflowExecutionStepRecord]:
    return []


class ActionOwnedWorkflowExecutionAppend(BaseModel):
    """Internal append command bound to an active durable action proof."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action_id: ActionId
    owner_id: ActionOwnerId
    fence: ActionFence
    opened_revision: SessionRevision
    lease_deadline: datetime
    write_epoch_id: WriteEpochId
    execution_record: WorkflowExecutionRecord
    step_records: list[WorkflowExecutionStepRecord] = Field(default_factory=_default_step_records)

    @field_validator("lease_deadline")
    @classmethod
    def validate_lease_deadline(cls, value: datetime) -> datetime:
        """Require UTC-aware durable action lease deadlines."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("lease_deadline must be timezone-aware UTC datetime")
        if value.utcoffset() != timedelta(0):
            raise ValueError("lease_deadline must use UTC")
        return value

    @model_validator(mode="after")
    def validate_child_execution_ids(self) -> Self:
        """Validate child rows are part of the bound execution append."""
        for step_record in self.step_records:
            if step_record.execution_id != self.execution_record.execution_id:
                raise ValueError("step execution_id must match parent execution_id")
        return self


class ExecutionLogQuery(BaseModel):
    """Owner-scoped workflow execution history query."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: SessionId | None = None
    run_id: WorkflowRunId | None = None
    workflow_id: WorkflowId | None = None
    trigger: WorkflowTriggerType | None = None
    emission_index: int | None = Field(default=None, ge=0)
    status: WorkflowExecutionStatus | None = None
    limit: int | None = Field(default=None, ge=1, le=200)
    cursor: WorkflowExecutionCursor | None = None
