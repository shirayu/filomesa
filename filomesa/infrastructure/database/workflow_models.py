"""Workflow execution history SQLModel database models."""

from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, String, event
from sqlmodel import JSON, Field, SQLModel  # pyright: ignore[reportUnknownVariableType]

from filomesa.domain.errors.codes import ErrorCode, WorkflowControl
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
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
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionId,
    WorkflowExecutionStatus,
)
from filomesa.infrastructure.database.model_utils import (
    ensure_utc_timezone as _ensure_utc_timezone,
)
from filomesa.infrastructure.database.model_utils import (
    utc_datetime_column as _utc_datetime_column,
)


class WorkflowExecution(SQLModel, table=True):
    """Workflow execution history record model."""

    __tablename__: ClassVar[str] = "workflow_executions"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        # Constraint/index names must fit PostgreSQL's 63-character identifier limit;
        # a couple of names below drop "trigger"/"_at" to stay under it after the
        # chat execution ownership moved from chat_id to session_id.
        Index(
            "uq_workflow_executions_session_run_workflow_event_emission",
            "session_id",
            "run_id",
            "workflow_id",
            "event_id",
            "trigger",
            "emission_index",
            unique=True,
        ),
        Index("idx_workflow_executions_session_id", "session_id"),
        Index("idx_workflow_executions_session_id_run_id", "session_id", "run_id"),
        Index("idx_workflow_executions_session_id_workflow_id", "session_id", "workflow_id"),
        Index(
            "idx_workflow_executions_run_id_started_at_execution_id",
            "run_id",
            "started_at",
            "execution_id",
        ),
        Index(
            "idx_workflow_executions_session_id_started_at_execution_id",
            "session_id",
            "started_at",
            "execution_id",
        ),
        Index(
            "idx_workflow_executions_session_id_status_started_execution_id",
            "session_id",
            "status",
            "started_at",
            "execution_id",
        ),
        Index("idx_workflow_executions_action_id", "action_id"),
        CheckConstraint(
            "(action_id IS NULL AND action_owner_id IS NULL AND action_fence IS NULL "
            "AND action_opened_revision IS NULL AND action_lease_deadline IS NULL "
            "AND action_write_epoch_id IS NULL) "
            "OR (action_id IS NOT NULL AND action_owner_id IS NOT NULL AND action_fence IS NOT NULL "
            "AND action_opened_revision IS NOT NULL AND action_lease_deadline IS NOT NULL "
            "AND action_write_epoch_id IS NOT NULL)",
            name="ck_workflow_executions_action_binding_shape",
        ),
    )

    execution_id: ExecutionId = Field(primary_key=True)
    session_id: SessionId = Field(
        sa_column=Column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False),
    )
    run_id: WorkflowRunId = Field(max_length=128)
    workflow_id: WorkflowId = Field()
    event_id: WorkflowEventId = Field(max_length=256)
    trigger: WorkflowTriggerType = Field(max_length=128)
    emission_index: int = Field(ge=0)
    status: WorkflowExecutionStatus = Field(max_length=32)
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    ended_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    error_code: ErrorCode | None = Field(default=None, sa_column=Column(String(128), nullable=True))
    summary: JsonObject | None = Field(default=None, sa_column=Column(JSON))
    action_id: ActionId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("durable_chat_actions.id", ondelete="CASCADE"), nullable=True),
    )
    action_owner_id: ActionOwnerId | None = Field(default=None)
    action_fence: ActionFence | None = Field(default=None, ge=1)
    action_opened_revision: SessionRevision | None = Field(default=None, ge=1)
    action_lease_deadline: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    action_write_epoch_id: WriteEpochId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("runtime_write_epochs.id"), nullable=True),
    )


event.listen(WorkflowExecution, "load", _ensure_utc_timezone)


class WorkflowExecutionStep(SQLModel, table=True):
    """Workflow execution step history model."""

    __tablename__: ClassVar[str] = "workflow_execution_steps"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    execution_id: ExecutionId = Field(
        sa_column=Column(
            ForeignKey("workflow_executions.execution_id", ondelete="CASCADE"),
            nullable=False,
            primary_key=True,
        ),
    )
    step_index: int = Field(primary_key=True, ge=0)
    step_id: WorkflowStepId | None = Field(default=None, max_length=128)
    step_type: WorkflowStepType = Field(max_length=128)
    control: WorkflowControl = Field(max_length=32)
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    ended_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    error_code: ErrorCode | None = Field(default=None, sa_column=Column(String(128), nullable=True))


event.listen(WorkflowExecutionStep, "load", _ensure_utc_timezone)
