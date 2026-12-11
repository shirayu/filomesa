"""Workflow execution history API endpoint tests."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, WorkflowControl
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.presentation.api.workflow_execution import append_workflow_execution, list_workflow_execution_logs
from filomesa.presentation.schemas.requests.workflow import (
    AppendWorkflowExecutionRequest,
    ListWorkflowExecutionLogsRequest,
)
from filomesa.usecase.common.workflow_execution_models import WorkflowExecutionLogEntry
from filomesa.usecase.workflow_execution import (
    AppendWorkflowExecutionUseCaseResponse,
    ListWorkflowExecutionLogsUseCaseResponse,
)


def _execution_record(session_id: uuid.UUID, workflow_id: uuid.UUID, started_at: datetime) -> WorkflowExecutionRecord:
    return WorkflowExecutionRecord(
        execution_id="exec-1",
        session_id=session_id,
        run_id="run-1",
        workflow_id=workflow_id,
        event_id="evt-1",
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=0,
        status=WorkflowExecutionStatus.COMPLETED,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        summary={"step_count": 1},
    )


def _step_record(execution_id: str, started_at: datetime) -> WorkflowExecutionStepRecord:
    return WorkflowExecutionStepRecord(
        execution_id=execution_id,
        step_index=0,
        step_id="step-1",
        step_type=WorkflowStepType.SET_VAR,
        control=WorkflowControl.CONTINUE,
        started_at=started_at,
        ended_at=started_at + timedelta(milliseconds=500),
    )


@pytest.mark.asyncio
async def test_list_workflow_execution_logs_requires_user_id() -> None:
    anonymous_user = User(id=None, username="guest", email="guest@example.com", role=UserRole.USER, is_active=True)
    usecase = AsyncMock()

    with pytest.raises(AppException) as exc_info:
        await list_workflow_execution_logs(
            request=ListWorkflowExecutionLogsRequest(),
            current_user=anonymous_user,
            usecase=usecase,
        )

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
    usecase.execute.assert_not_called()


@pytest.mark.asyncio
async def test_list_workflow_execution_logs_success(sample_user: User) -> None:
    assert sample_user.id is not None
    started_at = datetime.now(UTC)
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    execution_record = _execution_record(session_id, workflow_id, started_at)
    step_record = _step_record(execution_record.execution_id, started_at)
    usecase = AsyncMock()
    usecase.execute.return_value = ListWorkflowExecutionLogsUseCaseResponse(
        entries=[
            WorkflowExecutionLogEntry(
                execution_record=execution_record,
                step_records=[step_record],
            )
        ],
        next_cursor="cursor-1",
    )

    response = await list_workflow_execution_logs(
        request=ListWorkflowExecutionLogsRequest(session_id=session_id, limit=10),
        current_user=sample_user,
        usecase=usecase,
    )

    assert len(response.entries) == 1
    assert response.entries[0].execution_record.execution_id == "exec-1"
    assert response.entries[0].execution_record.session_id == session_id
    assert response.entries[0].execution_record.workflow_id == workflow_id
    assert response.entries[0].step_records[0].step_id == "step-1"
    assert response.next_cursor == "cursor-1"

    usecase.execute.assert_awaited_once()
    usecase_request = usecase.execute.await_args[0][0]
    assert usecase_request.user_id == sample_user.id
    assert usecase_request.query.session_id == session_id
    assert usecase_request.query.limit == 10


@pytest.mark.asyncio
async def test_list_workflow_execution_logs_maps_all_filters_to_query(sample_user: User) -> None:
    assert sample_user.id is not None
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    usecase = AsyncMock()
    usecase.execute.return_value = ListWorkflowExecutionLogsUseCaseResponse(entries=[], next_cursor=None)

    await list_workflow_execution_logs(
        request=ListWorkflowExecutionLogsRequest(
            session_id=session_id,
            run_id="run-filter",
            workflow_id=workflow_id,
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=3,
            status=WorkflowExecutionStatus.COMPLETED,
            limit=25,
            cursor="cursor-filter",
        ),
        current_user=sample_user,
        usecase=usecase,
    )

    usecase.execute.assert_awaited_once()
    usecase_request = usecase.execute.await_args[0][0]
    assert usecase_request.user_id == sample_user.id
    assert usecase_request.query.session_id == session_id
    assert usecase_request.query.run_id == "run-filter"
    assert usecase_request.query.workflow_id == workflow_id
    assert usecase_request.query.trigger == WorkflowTriggerType.CHAT_STREAM_FINISHED
    assert usecase_request.query.emission_index == 3
    assert usecase_request.query.status == WorkflowExecutionStatus.COMPLETED
    assert usecase_request.query.limit == 25
    assert usecase_request.query.cursor == "cursor-filter"


@pytest.mark.asyncio
async def test_append_workflow_execution_requires_user_id() -> None:
    anonymous_user = User(id=None, username="guest", email="guest@example.com", role=UserRole.USER, is_active=True)
    usecase = AsyncMock()
    started_at = datetime.now(UTC)
    execution_record = _execution_record(uuid.uuid4(), uuid.uuid4(), started_at)

    with pytest.raises(AppException) as exc_info:
        await append_workflow_execution(
            request=AppendWorkflowExecutionRequest(execution_record=execution_record),
            current_user=anonymous_user,
            usecase=usecase,
        )

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
    usecase.execute.assert_not_called()


@pytest.mark.asyncio
async def test_append_workflow_execution_success(sample_user: User) -> None:
    assert sample_user.id is not None
    started_at = datetime.now(UTC)
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    execution_record = _execution_record(session_id, workflow_id, started_at)
    step_record = _step_record(execution_record.execution_id, started_at)
    usecase = AsyncMock()
    usecase.execute.return_value = AppendWorkflowExecutionUseCaseResponse(persisted=True)

    response = await append_workflow_execution(
        request=AppendWorkflowExecutionRequest(execution_record=execution_record, step_records=[step_record]),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.persisted is True
    usecase.execute.assert_awaited_once()
    usecase_request = usecase.execute.await_args[0][0]
    assert usecase_request.user_id == sample_user.id
    assert usecase_request.execution_record == execution_record
    assert usecase_request.step_records == [step_record]


@pytest.mark.asyncio
async def test_append_workflow_execution_reports_not_persisted(sample_user: User) -> None:
    assert sample_user.id is not None
    started_at = datetime.now(UTC)
    execution_record = _execution_record(uuid.uuid4(), uuid.uuid4(), started_at)
    usecase = AsyncMock()
    usecase.execute.return_value = AppendWorkflowExecutionUseCaseResponse(persisted=False)

    response = await append_workflow_execution(
        request=AppendWorkflowExecutionRequest(execution_record=execution_record),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.persisted is False
