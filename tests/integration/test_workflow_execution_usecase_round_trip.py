"""Integration test for the append-then-list workflow execution use case round trip."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.workflow_execution import (
    AppendWorkflowExecutionUseCase,
    AppendWorkflowExecutionUseCaseRequest,
    ListWorkflowExecutionLogsUseCase,
    ListWorkflowExecutionLogsUseCaseRequest,
)
from tests.integration.test_helpers import create_committed_test_user


def _build_session(session_id: uuid.UUID, user_id: uuid.UUID, at: datetime) -> DomainChatSession:
    return DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="workflow history",
        created_at=at,
        last_activity=at,
        metadata=ChatSessionMetadata(message_count=0, models_used=None),
    )


@pytest.mark.asyncio
async def test_append_usecase_result_is_readable_via_list_usecase(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """The append use case's write is visible through the list use case (the new endpoint's read path)."""
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        await pg_uow.commit()

    execution = WorkflowExecutionRecord(
        execution_id="exec-append-usecase",
        session_id=session_id,
        run_id="run-append-usecase",
        workflow_id=uuid.uuid4(),
        event_id="evt-append-usecase",
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=0,
        status=WorkflowExecutionStatus.COMPLETED,
        started_at=now,
        ended_at=now + timedelta(seconds=1),
        error_code=None,
        summary={"ok": True},
    )
    step = WorkflowExecutionStepRecord(
        execution_id=execution.execution_id,
        step_index=0,
        step_id="step-0",
        step_type=WorkflowStepType.NOTIFY_USER,
        control=WorkflowControl.CONTINUE,
        started_at=now,
        ended_at=now + timedelta(seconds=1),
        error_code=None,
    )

    append_usecase = AppendWorkflowExecutionUseCase(pg_uow)
    append_response = await append_usecase.execute(
        AppendWorkflowExecutionUseCaseRequest(
            user_id=user_id,
            execution_record=execution,
            step_records=[step],
        )
    )
    assert append_response.persisted is True

    list_usecase = ListWorkflowExecutionLogsUseCase(pg_uow)
    list_response = await list_usecase.execute(
        ListWorkflowExecutionLogsUseCaseRequest(
            user_id=user_id,
            query=ExecutionLogQuery(run_id="run-append-usecase"),
        )
    )

    assert [entry.execution_record.execution_id for entry in list_response.entries] == ["exec-append-usecase"]
    assert [step.execution_id for step in list_response.entries[0].step_records] == ["exec-append-usecase"]
