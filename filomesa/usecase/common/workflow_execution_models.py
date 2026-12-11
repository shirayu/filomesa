"""Workflow execution use-case models."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)


class WorkflowExecutionLogEntry(BaseModel):
    """Execution history row with child step records."""

    model_config = ConfigDict(extra="forbid")

    execution_record: WorkflowExecutionRecord
    step_records: list[WorkflowExecutionStepRecord]
