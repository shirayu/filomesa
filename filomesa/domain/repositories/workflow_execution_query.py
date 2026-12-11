"""Workflow execution history query repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionId,
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)


@runtime_checkable
class WorkflowExecutionQueryRepositoryInterface(Protocol):
    """Interface for workflow execution history read operations."""

    async def list_execution_logs(
        self,
        user_id: UserId,
        query: ExecutionLogQuery,
    ) -> tuple[list[WorkflowExecutionRecord], WorkflowExecutionCursor | None]:
        """List owner-scoped execution logs and return an optional next-page cursor."""
        ...  # pragma: no cover

    async def list_step_records(
        self,
        user_id: UserId,
        execution_ids: list[ExecutionId],
    ) -> list[WorkflowExecutionStepRecord]:
        """Load owner-scoped child step records for the selected execution IDs."""
        ...  # pragma: no cover
