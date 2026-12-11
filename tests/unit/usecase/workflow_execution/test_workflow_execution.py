"""Tests for workflow execution history use cases."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode, WorkflowControl
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.usecase.workflow_execution import (
    AppendWorkflowExecutionUseCase,
    AppendWorkflowExecutionUseCaseRequest,
    ListWorkflowExecutionLogsUseCase,
    ListWorkflowExecutionLogsUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.stubs.workflow_execution_repositories import (
    StubWorkflowExecutionCommandRepository,
    StubWorkflowExecutionQueryRepository,
)


def _execution_record(
    *,
    session_id: uuid.UUID,
    workflow_id: uuid.UUID,
    started_at: datetime,
    execution_id: str = "exec-1",
    run_id: str = "run-1",
    event_id: str = "evt-1",
    status: WorkflowExecutionStatus = WorkflowExecutionStatus.COMPLETED,
) -> WorkflowExecutionRecord:
    ended_at = started_at + timedelta(seconds=1)
    if status == WorkflowExecutionStatus.FAILED:
        return WorkflowExecutionRecord(
            execution_id=execution_id,
            session_id=session_id,
            run_id=run_id,
            workflow_id=workflow_id,
            event_id=event_id,
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=0,
            status=status,
            started_at=started_at,
            ended_at=ended_at,
            error_code=ChatErrorCode.GENERAL,
            summary=None,
        )
    return WorkflowExecutionRecord(
        execution_id=execution_id,
        session_id=session_id,
        run_id=run_id,
        workflow_id=workflow_id,
        event_id=event_id,
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=0,
        status=status,
        started_at=started_at,
        ended_at=ended_at,
        error_code=None,
        summary={"ok": True},
    )


def _step_record(
    *,
    execution_id: str,
    step_index: int,
    started_at: datetime,
) -> WorkflowExecutionStepRecord:
    return WorkflowExecutionStepRecord(
        execution_id=execution_id,
        step_index=step_index,
        step_id=f"step-{step_index}",
        step_type=WorkflowStepType.SET_VAR,
        control=WorkflowControl.CONTINUE,
        started_at=started_at,
        ended_at=started_at + timedelta(milliseconds=500),
        error_code=None,
    )


def test_append_request_step_records_default_isolation() -> None:
    request1 = AppendWorkflowExecutionUseCaseRequest(
        user_id=uuid.uuid4(),
        execution_record=_execution_record(
            session_id=uuid.uuid4(), workflow_id=uuid.uuid4(), started_at=datetime.now(UTC)
        ),
    )
    request2 = AppendWorkflowExecutionUseCaseRequest(
        user_id=uuid.uuid4(),
        execution_record=_execution_record(
            session_id=uuid.uuid4(), workflow_id=uuid.uuid4(), started_at=datetime.now(UTC)
        ),
    )

    request1.step_records.append(
        _step_record(execution_id=request1.execution_record.execution_id, step_index=0, started_at=datetime.now(UTC))
    )

    assert len(request1.step_records) == 1
    assert request2.step_records == []


@pytest.mark.asyncio
async def test_append_persists_execution_for_owned_session() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=user_id))

    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    step = _step_record(execution_id=execution.execution_id, step_index=0, started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    response = await usecase.execute(
        AppendWorkflowExecutionUseCaseRequest(
            user_id=user_id,
            execution_record=execution,
            step_records=[step],
        )
    )

    assert response.persisted is True
    assert [record.execution_id for record in uow._workflow_execution_command.execution_records] == [
        execution.execution_id
    ]
    stored_steps = uow._workflow_execution_query._command_repo.step_records_by_execution_id[execution.execution_id]
    assert [stored.execution_id for stored in stored_steps] == [execution.execution_id]
    uow.assert_committed()


@pytest.mark.asyncio
async def test_append_skips_non_persisted_session() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    response = await usecase.execute(
        AppendWorkflowExecutionUseCaseRequest(
            user_id=user_id,
            execution_record=execution,
            step_records=[_step_record(execution_id=execution.execution_id, step_index=0, started_at=now)],
        )
    )

    assert response.persisted is False
    assert uow._workflow_execution_command.execution_records == []
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_append_skips_persistence_for_cross_owner_session() -> None:
    uow = StubUnitOfWork()
    owner_user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=owner_user_id))

    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    response = await usecase.execute(
        AppendWorkflowExecutionUseCaseRequest(
            user_id=other_user_id,
            execution_record=execution,
            step_records=[_step_record(execution_id=execution.execution_id, step_index=0, started_at=now)],
        )
    )

    assert response.persisted is False
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_append_rejects_mismatched_step_execution_id() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=user_id))

    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            AppendWorkflowExecutionUseCaseRequest(
                user_id=user_id,
                execution_record=execution,
                step_records=[_step_record(execution_id="other-execution", step_index=0, started_at=now)],
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_append_maps_command_value_error_to_app_exception() -> None:
    class FailingWorkflowExecutionCommandRepository(StubWorkflowExecutionCommandRepository):
        async def append_execution(
            self,
            user_id: uuid.UUID,
            execution_record: WorkflowExecutionRecord,
            step_records: list[WorkflowExecutionStepRecord],
        ) -> bool:
            _ = (user_id, execution_record, step_records)
            raise ValueError("bad execution payload")

    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=user_id))
    uow._workflow_execution_command = FailingWorkflowExecutionCommandRepository()

    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            AppendWorkflowExecutionUseCaseRequest(
                user_id=user_id,
                execution_record=execution,
                step_records=[_step_record(execution_id=execution.execution_id, step_index=0, started_at=now)],
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_append_reports_not_persisted_when_command_repository_rejects_without_effect() -> None:
    class RejectingWorkflowExecutionCommandRepository(StubWorkflowExecutionCommandRepository):
        async def append_execution(
            self,
            user_id: uuid.UUID,
            execution_record: WorkflowExecutionRecord,
            step_records: list[WorkflowExecutionStepRecord],
        ) -> bool:
            _ = (user_id, execution_record, step_records)
            return False

    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=user_id))
    uow._workflow_execution_command = RejectingWorkflowExecutionCommandRepository()

    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    response = await usecase.execute(
        AppendWorkflowExecutionUseCaseRequest(
            user_id=user_id,
            execution_record=execution,
            step_records=[_step_record(execution_id=execution.execution_id, step_index=0, started_at=now)],
        )
    )

    assert response.persisted is False
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_list_returns_records_with_child_step_records() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    step0 = _step_record(execution_id=execution.execution_id, step_index=0, started_at=now)
    step1 = _step_record(execution_id=execution.execution_id, step_index=1, started_at=now + timedelta(seconds=1))
    await uow._workflow_execution_command.append_execution(user_id, execution, [step0, step1])
    uow._workflow_execution_query.next_cursor = "cursor-1"

    usecase = ListWorkflowExecutionLogsUseCase(uow)
    response = await usecase.execute(
        ListWorkflowExecutionLogsUseCaseRequest(
            user_id=user_id,
            query=ExecutionLogQuery(session_id=session_id, limit=10),
        )
    )

    assert len(response.entries) == 1
    assert response.entries[0].execution_record.execution_id == execution.execution_id
    assert [step.step_index for step in response.entries[0].step_records] == [0, 1]
    assert response.next_cursor == "cursor-1"
    assert uow._workflow_execution_query.last_query is not None
    assert uow._workflow_execution_query.last_query[0] == user_id
    assert uow._workflow_execution_query.last_query[1].session_id == session_id
    assert uow._workflow_execution_query.last_query[1].limit == 10


@pytest.mark.asyncio
async def test_list_ignores_step_records_not_in_listed_executions() -> None:
    class QueryRepositoryWithOrphanStep(StubWorkflowExecutionQueryRepository):
        async def list_step_records(
            self,
            user_id: uuid.UUID,
            execution_ids: list[str],
        ) -> list[WorkflowExecutionStepRecord]:
            records = await super().list_step_records(user_id, execution_ids)
            records.append(_step_record(execution_id="orphan-execution", step_index=99, started_at=datetime.now(UTC)))
            return records

    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    step = _step_record(execution_id=execution.execution_id, step_index=0, started_at=now)
    await uow._workflow_execution_command.append_execution(user_id, execution, [step])
    uow._workflow_execution_query = QueryRepositoryWithOrphanStep(uow._workflow_execution_command)

    usecase = ListWorkflowExecutionLogsUseCase(uow)
    response = await usecase.execute(
        ListWorkflowExecutionLogsUseCaseRequest(
            user_id=user_id,
            query=ExecutionLogQuery(session_id=session_id, limit=10),
        )
    )

    assert len(response.entries) == 1
    assert response.entries[0].execution_record.execution_id == execution.execution_id
    assert [record.execution_id for record in response.entries[0].step_records] == [execution.execution_id]
    assert [record.step_index for record in response.entries[0].step_records] == [0]


@pytest.mark.asyncio
async def test_list_maps_query_validation_error_to_app_exception() -> None:
    class FailingWorkflowExecutionQueryRepository(StubWorkflowExecutionQueryRepository):
        async def list_execution_logs(
            self,
            user_id: uuid.UUID,
            query: ExecutionLogQuery,
        ) -> tuple[list[WorkflowExecutionRecord], WorkflowExecutionCursor | None]:
            _ = (user_id, query)
            raise ValueError("invalid cursor")

    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    query = ExecutionLogQuery(run_id="run-1")
    uow._workflow_execution_query = FailingWorkflowExecutionQueryRepository(uow._workflow_execution_command)
    usecase = ListWorkflowExecutionLogsUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(ListWorkflowExecutionLogsUseCaseRequest(user_id=user_id, query=query))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_list_maps_non_value_query_error_to_app_exception() -> None:
    class FailingWorkflowExecutionQueryRepository(StubWorkflowExecutionQueryRepository):
        async def list_execution_logs(
            self,
            user_id: uuid.UUID,
            query: ExecutionLogQuery,
        ) -> tuple[list[WorkflowExecutionRecord], WorkflowExecutionCursor | None]:
            _ = (user_id, query)
            raise KeyError("started_at")

    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    query = ExecutionLogQuery(run_id="run-1")
    uow._workflow_execution_query = FailingWorkflowExecutionQueryRepository(uow._workflow_execution_command)
    usecase = ListWorkflowExecutionLogsUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(ListWorkflowExecutionLogsUseCaseRequest(user_id=user_id, query=query))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_append_emits_audit_warning_for_failed_execution(caplog: pytest.LogCaptureFixture) -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=user_id))

    execution = _execution_record(
        session_id=session_id,
        workflow_id=uuid.uuid4(),
        started_at=now,
        status=WorkflowExecutionStatus.FAILED,
    )
    step = _step_record(execution_id=execution.execution_id, step_index=0, started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    with caplog.at_level(logging.WARNING, logger="filomesa.usecase.workflow_execution"):
        response = await usecase.execute(
            AppendWorkflowExecutionUseCaseRequest(
                user_id=user_id,
                execution_record=execution,
                step_records=[step],
            )
        )

    assert response.persisted is True
    assert any("audit: workflow runtime failure" in r.message for r in caplog.records)
    audit_record = next(r for r in caplog.records if "audit: workflow runtime failure" in r.message)
    assert audit_record.levelno == logging.WARNING
    assert str(execution.workflow_id) in str(audit_record.__dict__.get("workflow_id", ""))


@pytest.mark.asyncio
async def test_append_does_not_emit_audit_warning_for_completed_execution(caplog: pytest.LogCaptureFixture) -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    uow._chat_session_query.add_session(ChatSession.create(session_id=session_id, user_id=user_id))

    execution = _execution_record(session_id=session_id, workflow_id=uuid.uuid4(), started_at=now)
    step = _step_record(execution_id=execution.execution_id, step_index=0, started_at=now)
    usecase = AppendWorkflowExecutionUseCase(uow)

    with caplog.at_level(logging.WARNING, logger="filomesa.usecase.workflow_execution"):
        await usecase.execute(
            AppendWorkflowExecutionUseCaseRequest(
                user_id=user_id,
                execution_record=execution,
                step_records=[step],
            )
        )

    assert not any("audit: workflow runtime failure" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_list_forwards_query_filters_to_repository() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    query = ExecutionLogQuery.model_validate(
        {
            "run_id": "run-filter",
            "emission_index": 2,
            "status": WorkflowExecutionStatus.FAILED,
            "limit": 5,
            "cursor": "cursor-filter",
        }
    )
    usecase = ListWorkflowExecutionLogsUseCase(uow)

    await usecase.execute(ListWorkflowExecutionLogsUseCaseRequest(user_id=user_id, query=query))

    assert uow._workflow_execution_query.last_query is not None
    assert uow._workflow_execution_query.last_query[0] == user_id
    assert uow._workflow_execution_query.last_query[1] == query
