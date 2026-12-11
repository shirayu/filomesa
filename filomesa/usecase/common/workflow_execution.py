"""Workflow execution use-case helpers."""

from __future__ import annotations

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionStepRecord,
)
from filomesa.usecase.common.workflow_execution_models import WorkflowExecutionLogEntry


async def list_workflow_execution_log_entries(
    uow: UnitOfWorkInterface,
    *,
    user_id: UserId,
    query: ExecutionLogQuery,
) -> tuple[list[WorkflowExecutionLogEntry], WorkflowExecutionCursor | None]:
    """List workflow execution log entries with child step records."""
    try:
        execution_records, next_cursor = await uow.workflow_execution_query.list_execution_logs(user_id, query)
        step_records = await uow.workflow_execution_query.list_step_records(
            user_id,
            [record.execution_id for record in execution_records],
        )
    except (ValueError, TypeError, KeyError) as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "invalid execution log query",
        ) from exc

    # lint: primitive-type-exempt - workflow-execution-history correlation identifier
    step_records_by_execution_id: dict[str, list[WorkflowExecutionStepRecord]] = {
        record.execution_id: [] for record in execution_records
    }
    for step_record in step_records:
        if step_record.execution_id in step_records_by_execution_id:
            step_records_by_execution_id[step_record.execution_id].append(step_record)

    entries = [
        WorkflowExecutionLogEntry(
            execution_record=record,
            step_records=step_records_by_execution_id.get(record.execution_id, []),
        )
        for record in execution_records
    ]
    return entries, next_cursor
