"""Workflow execution history use cases."""

from __future__ import annotations

import logging

from pydantic import Field

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.common.workflow_execution import list_workflow_execution_log_entries
from filomesa.usecase.common.workflow_execution_models import WorkflowExecutionLogEntry

logger = logging.getLogger(__name__)


def _default_step_records() -> list[WorkflowExecutionStepRecord]:
    return []


class AppendWorkflowExecutionUseCaseRequest(UseCaseRequest):
    """Request for appending one workflow execution history record."""

    user_id: UserId
    execution_record: WorkflowExecutionRecord
    step_records: list[WorkflowExecutionStepRecord] = Field(default_factory=_default_step_records)


class AppendWorkflowExecutionUseCaseResponse(UseCaseResponse):
    """Response for appending workflow execution history."""

    persisted: bool


class AppendWorkflowExecutionUseCase(
    BaseUseCase[AppendWorkflowExecutionUseCaseRequest, AppendWorkflowExecutionUseCaseResponse]
):
    """Use case for appending workflow execution history."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: AppendWorkflowExecutionUseCaseRequest) -> AppendWorkflowExecutionUseCaseResponse:
        async with self._uow:
            session = await self._uow.chat_session_query.get_session_by_id_for_user(
                request.user_id,
                request.execution_record.session_id,
            )
            if session is None:
                # Temp chat sessions are not persisted in backend execution history.
                # Sessions owned by other users are indistinguishable from missing ones.
                return AppendWorkflowExecutionUseCaseResponse(persisted=False)

            self._validate_step_records(request.execution_record, request.step_records)

            try:
                persisted = await self._uow.workflow_execution_command.append_execution(
                    request.user_id,
                    request.execution_record,
                    request.step_records,
                )
            except ValueError as exc:
                logger.warning(
                    "audit: workflow execution append failed",
                    extra={
                        "execution_id": str(request.execution_record.execution_id),
                        "workflow_id": str(request.execution_record.workflow_id),
                        "user_id": str(request.user_id),
                        "error": str(exc),
                    },
                )
                raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc)) from exc

            if request.execution_record.status == WorkflowExecutionStatus.FAILED:
                logger.warning(
                    "audit: workflow runtime failure",
                    extra={
                        "execution_id": str(request.execution_record.execution_id),
                        "workflow_id": str(request.execution_record.workflow_id),
                        "trigger": str(request.execution_record.trigger),
                        "error_code": str(request.execution_record.error_code),
                        "user_id": str(request.user_id),
                    },
                )

            if not persisted:
                return AppendWorkflowExecutionUseCaseResponse(persisted=False)

            await self._uow.commit()
            return AppendWorkflowExecutionUseCaseResponse(persisted=True)

    @staticmethod
    def _validate_step_records(
        execution_record: WorkflowExecutionRecord,
        step_records: list[WorkflowExecutionStepRecord],
    ) -> None:
        for step_record in step_records:
            if step_record.execution_id != execution_record.execution_id:
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    "step execution_id must match parent execution_id",
                )


class ListWorkflowExecutionLogsUseCaseRequest(UseCaseRequest):
    """Request for listing workflow execution history."""

    user_id: UserId
    query: ExecutionLogQuery


class ListWorkflowExecutionLogsUseCaseResponse(UseCaseResponse):
    """Response for listing workflow execution history."""

    entries: list[WorkflowExecutionLogEntry]
    next_cursor: WorkflowExecutionCursor | None


class ListWorkflowExecutionLogsUseCase(
    BaseUseCase[ListWorkflowExecutionLogsUseCaseRequest, ListWorkflowExecutionLogsUseCaseResponse]
):
    """Use case for listing owner-scoped workflow execution history."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(
        self, request: ListWorkflowExecutionLogsUseCaseRequest
    ) -> ListWorkflowExecutionLogsUseCaseResponse:
        async with self._uow:
            entries, next_cursor = await list_workflow_execution_log_entries(
                self._uow,
                user_id=request.user_id,
                query=request.query,
            )
            return ListWorkflowExecutionLogsUseCaseResponse(entries=entries, next_cursor=next_cursor)
