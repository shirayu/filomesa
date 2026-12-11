"""In-memory workflow execution repository stubs for unit tests."""

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    ExecutionId,
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)


class StubWorkflowExecutionCommandRepository:
    """Stub workflow execution command repository."""

    def __init__(self) -> None:
        self.execution_records: list[WorkflowExecutionRecord] = []
        self.step_records_by_execution_id: dict[ExecutionId, list[WorkflowExecutionStepRecord]] = {}

    async def append_execution(
        self,
        user_id: UserId,
        execution_record: WorkflowExecutionRecord,
        step_records: list[WorkflowExecutionStepRecord],
    ) -> bool:
        """Append one execution record and its step records."""
        _ = user_id
        self.execution_records.append(execution_record)
        self.step_records_by_execution_id[execution_record.execution_id] = list(step_records)
        return True

    async def append_action_owned_execution(
        self,
        command: ActionOwnedWorkflowExecutionAppend,
    ) -> bool:
        """Append one action-owned execution record and its step records."""
        self.execution_records.append(command.execution_record)
        self.step_records_by_execution_id[command.execution_record.execution_id] = list(command.step_records)
        return True


class StubWorkflowExecutionQueryRepository:
    """Stub workflow execution query repository."""

    def __init__(self, command_repo: StubWorkflowExecutionCommandRepository) -> None:
        self._command_repo = command_repo
        self.next_cursor: WorkflowExecutionCursor | None = None
        self.last_query: tuple[UserId, ExecutionLogQuery] | None = None

    async def list_execution_logs(
        self,
        user_id: UserId,
        query: ExecutionLogQuery,
    ) -> tuple[list[WorkflowExecutionRecord], WorkflowExecutionCursor | None]:
        """Return all currently stored records and configured cursor."""
        self.last_query = (user_id, query)
        return list(self._command_repo.execution_records), self.next_cursor

    async def list_step_records(
        self,
        user_id: UserId,
        execution_ids: list[ExecutionId],
    ) -> list[WorkflowExecutionStepRecord]:
        """Return child step records for the given execution IDs."""
        _ = user_id
        step_records: list[WorkflowExecutionStepRecord] = []
        for execution_id in execution_ids:
            step_records.extend(self._command_repo.step_records_by_execution_id.get(execution_id, []))
        return step_records
