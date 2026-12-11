"""Workflow execution history command repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)


@runtime_checkable
class WorkflowExecutionCommandRepositoryInterface(Protocol):
    """Interface for workflow execution history write operations."""

    async def append_execution(
        self,
        user_id: UserId,
        execution_record: WorkflowExecutionRecord,
        step_records: list[WorkflowExecutionStepRecord],
    ) -> bool:
        """Append one execution and its child steps atomically after ownership validation."""
        ...  # pragma: no cover

    async def append_action_owned_execution(
        self,
        command: ActionOwnedWorkflowExecutionAppend,
    ) -> bool:
        """Append execution history only when the durable action proof is still active."""
        ...  # pragma: no cover
