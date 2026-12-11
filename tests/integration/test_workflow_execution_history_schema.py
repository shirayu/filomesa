"""Integration tests for workflow execution history schema and session cleanup behavior."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect
from sqlalchemy.engine.interfaces import ReflectedIndex
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlmodel import select

from filomesa.domain.errors.codes import ChatErrorCode, WorkflowControl
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStatus
from filomesa.infrastructure.database.models import WorkflowExecution, WorkflowExecutionStep
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _active_session(uow: SqlAlchemyUnitOfWork) -> AsyncSession:
    """Return active DB session from entered UnitOfWork."""
    session = uow._session
    if session is None:
        raise AssertionError("UnitOfWork session is not active")
    return session


def _build_session(session_id: uuid.UUID, user_id: uuid.UUID, *, last_activity: datetime) -> DomainChatSession:
    """Build a minimal domain chat session."""
    return DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Workflow history session",
        created_at=last_activity,
        last_activity=last_activity,
        metadata=ChatSessionMetadata(message_count=0, models_used=None),
    )


def _build_execution(
    *,
    execution_id: str,
    session_id: uuid.UUID,
    workflow_id: uuid.UUID,
    run_id: str,
    event_id: str,
    started_at: datetime,
) -> WorkflowExecution:
    """Build workflow execution row."""
    return WorkflowExecution(
        execution_id=execution_id,
        session_id=session_id,
        run_id=run_id,
        workflow_id=workflow_id,
        event_id=event_id,
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=0,
        status=WorkflowExecutionStatus.COMPLETED,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=None,
        summary={"ok": True},
    )


def _build_step(*, execution_id: str, step_index: int, started_at: datetime) -> WorkflowExecutionStep:
    """Build workflow execution step row."""
    return WorkflowExecutionStep(
        execution_id=execution_id,
        step_index=step_index,
        step_id=f"step-{step_index}",
        step_type=WorkflowStepType.NOTIFY_USER,
        control=WorkflowControl.CONTINUE,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=ChatErrorCode.GENERAL if step_index == 1 else None,
    )


@pytest.mark.asyncio
async def test_workflow_execution_history_constraints(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Schema should enforce unique execution and step constraints."""
    run_prefix = uuid.uuid4().hex[:8]
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    now = datetime.now(UTC)
    exec_id_1 = f"exec-{run_prefix}-1"
    exec_id_2 = f"exec-{run_prefix}-2"
    run_id = f"run-{run_prefix}"
    event_id_1 = f"evt-{run_prefix}-1"

    async with pg_uow:
        created = await pg_uow.user.create_user(
            username=f"user_{uuid.uuid4().hex[:8]}",
            email=f"user_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        await pg_uow.commit()
    assert created.id is not None
    user_id = created.id

    async with pg_uow:
        active_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, last_activity=now))
        active_session.add(
            _build_execution(
                execution_id=exec_id_1,
                session_id=session_id,
                workflow_id=workflow_id,
                run_id=run_id,
                event_id=event_id_1,
                started_at=now,
            )
        )
        active_session.add(_build_step(execution_id=exec_id_1, step_index=0, started_at=now))
        await pg_uow.commit()

    async with pg_uow:
        active_session = _active_session(pg_uow)
        active_session.add(
            _build_execution(
                execution_id=exec_id_2,
                session_id=session_id,
                workflow_id=workflow_id,
                run_id=run_id,
                event_id=event_id_1,
                started_at=now + timedelta(seconds=10),
            )
        )
        with pytest.raises(IntegrityError):
            await pg_uow.commit()
        await pg_uow.rollback()

    async with pg_uow:
        active_session = _active_session(pg_uow)
        active_session.add(
            _build_step(
                execution_id=exec_id_1,
                step_index=0,
                started_at=now + timedelta(seconds=20),
            )
        )
        with pytest.raises(IntegrityError):
            await pg_uow.commit()
        await pg_uow.rollback()


@pytest.mark.asyncio
async def test_workflow_execution_history_run_scope_index_exists(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Schema should expose the run-scope access path index."""
    async with pg_uow:
        active_session = _active_session(pg_uow)

        def _get_indexes(sync_session: Session) -> Sequence[ReflectedIndex]:
            bind = sync_session.get_bind()
            return inspect(bind).get_indexes("workflow_executions")

        indexes = await active_session.run_sync(_get_indexes)

    index_by_name = {str(index["name"]): index for index in indexes}
    run_scope_index = index_by_name["idx_workflow_executions_run_id_started_at_execution_id"]
    assert run_scope_index["column_names"] == ["run_id", "started_at", "execution_id"]


@pytest.mark.asyncio
async def test_delete_session_removes_execution_history(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """delete_session should remove workflow_executions and workflow_execution_steps rows."""
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        created = await pg_uow.user.create_user(
            username=f"user_{uuid.uuid4().hex[:8]}",
            email=f"user_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        await pg_uow.commit()
    assert created.id is not None
    user_id = created.id

    run_prefix = uuid.uuid4().hex[:8]
    exec_id = f"exec-{run_prefix}-del"

    async with pg_uow:
        active_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, last_activity=now))
        active_session.add(
            _build_execution(
                execution_id=exec_id,
                session_id=session_id,
                workflow_id=uuid.uuid4(),
                run_id=f"run-{run_prefix}-del",
                event_id=f"evt-{run_prefix}-del",
                started_at=now,
            )
        )
        active_session.add(_build_step(execution_id=exec_id, step_index=0, started_at=now))
        await pg_uow.commit()

    async with pg_uow:
        deleted = await pg_uow.chat_session_command.delete_session(session_id)
        assert deleted is True
        await pg_uow.commit()

    async with pg_uow:
        active_session = _active_session(pg_uow)
        executions = (
            (await active_session.execute(select(WorkflowExecution).where(WorkflowExecution.session_id == session_id)))
            .scalars()
            .all()
        )
        steps = (
            (
                await active_session.execute(
                    select(WorkflowExecutionStep).where(WorkflowExecutionStep.execution_id == exec_id)
                )
            )
            .scalars()
            .all()
        )
        assert executions == []
        assert steps == []
