"""Integration coverage for durable runtime owner delete cascade."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStatus
from filomesa.infrastructure.database.models import WorkflowExecution as InfraWorkflowExecution
from filomesa.infrastructure.database.models import WorkflowExecutionStep as InfraWorkflowExecutionStep
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.factories import (
    make_action_fence,
    make_session_revision,
)
from tests.integration.test_durable_action_lifecycle_matrix import _create_open_action


@pytest.mark.asyncio
async def test_delete_session_for_user_cascades_runtime_rows_with_current_epoch(db_session: AsyncSession) -> None:
    repository, action, opened = await _create_open_action(db_session)
    now = datetime.now(UTC)
    db_session.add(
        InfraWorkflowExecution(
            execution_id="exec-delete-cascade",
            session_id=action.session_id,
            run_id="run-delete-cascade",
            workflow_id=uuid.uuid4(),
            event_id="evt-delete-cascade",
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=0,
            status=WorkflowExecutionStatus.COMPLETED,
            started_at=now,
            ended_at=now + timedelta(seconds=1),
            error_code=None,
            summary={},
            action_id=action.action_id,
            action_owner_id=uuid.uuid4(),
            action_fence=make_action_fence(1),
            action_opened_revision=make_session_revision(2),
            action_lease_deadline=opened.claim_deadline,
            action_write_epoch_id=opened.write_epoch_id,
        )
    )
    db_session.add(
        InfraWorkflowExecutionStep(
            execution_id="exec-delete-cascade",
            step_index=0,
            step_id="step-delete-cascade",
            step_type=WorkflowStepType.NOTIFY_USER,
            control=WorkflowControl.CONTINUE,
            started_at=now,
            ended_at=now + timedelta(seconds=1),
            error_code=None,
        )
    )
    await db_session.flush()
    session_repository = ChatSessionRepositoryImpl(db_session)

    deleted = await session_repository.delete_session_for_user(action.user_id, action.session_id, expected_revision=2)

    assert deleted is True
    assert await session_repository.get_session_by_id_for_user(action.user_id, action.session_id) is None
    assert await repository.get_action(action.action_id) is None
    assert await _count_rows(db_session, "chat_session_settlements", action.session_id) == 0
    assert await _count_rows(db_session, "workflow_executions", action.session_id) == 0
    assert await _count_rows(db_session, "durable_chat_actions", action.session_id) == 0
    step_count = (
        await db_session.execute(
            text("SELECT count(*) FROM workflow_execution_steps WHERE execution_id = 'exec-delete-cascade'")
        )
    ).scalar_one()
    assert step_count == 0


async def _count_rows(db_session: AsyncSession, table: str, session_id: uuid.UUID) -> int:
    statement_by_table = {
        "chat_session_settlements": text(
            "SELECT count(*) FROM chat_session_settlements WHERE session_id = :session_id"
        ),
        "workflow_executions": text("SELECT count(*) FROM workflow_executions WHERE session_id = :session_id"),
        "durable_chat_actions": text("SELECT count(*) FROM durable_chat_actions WHERE session_id = :session_id"),
    }
    return int((await db_session.execute(statement_by_table[table], {"session_id": session_id})).scalar_one())
