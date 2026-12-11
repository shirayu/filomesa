"""Integration tests for workflow execution repository via UnitOfWork."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from filomesa.domain.errors.codes import ChatErrorCode, WorkflowControl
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


def _build_execution(
    *,
    execution_id: str,
    session_id: uuid.UUID,
    workflow_id: uuid.UUID,
    run_id: str,
    event_id: str,
    started_at: datetime,
    emission_index: int = 0,
) -> WorkflowExecutionRecord:
    return WorkflowExecutionRecord(
        execution_id=execution_id,
        session_id=session_id,
        run_id=run_id,
        workflow_id=workflow_id,
        event_id=event_id,
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=emission_index,
        status=WorkflowExecutionStatus.COMPLETED,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=None,
        summary={"ok": True},
    )


def _build_step(execution_id: str, step_index: int, started_at: datetime) -> WorkflowExecutionStepRecord:
    return WorkflowExecutionStepRecord(
        execution_id=execution_id,
        step_index=step_index,
        step_id=f"step-{step_index}",
        step_type=WorkflowStepType.NOTIFY_USER,
        control=WorkflowControl.FAIL if step_index == 1 else WorkflowControl.CONTINUE,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=ChatErrorCode.GENERAL if step_index == 1 else None,
    )


@pytest.mark.asyncio
async def test_append_execution_is_idempotent_for_duplicate_natural_key(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Duplicate append on natural key should be a no-op."""
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    now = datetime.now(UTC)
    p = uuid.uuid4().hex[:8]
    exec_id_1, exec_id_2 = f"exec-{p}-1", f"exec-{p}-2"
    run_id, event_id = f"run-{p}", f"evt-{p}"

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))

        first = _build_execution(
            execution_id=exec_id_1,
            session_id=session_id,
            workflow_id=workflow_id,
            run_id=run_id,
            event_id=event_id,
            started_at=now,
        )
        duplicate = first.model_copy(update={"execution_id": exec_id_2})

        await pg_uow.workflow_execution_command.append_execution(user_id, first, [_build_step(exec_id_1, 0, now)])
        await pg_uow.workflow_execution_command.append_execution(user_id, duplicate, [_build_step(exec_id_2, 0, now)])
        await pg_uow.commit()

    async with pg_uow:
        records, _ = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert [record.execution_id for record in records] == [exec_id_1]
        steps = await pg_uow.workflow_execution_query.list_step_records(user_id, [exec_id_1, exec_id_2])
        assert [step.execution_id for step in steps] == [exec_id_1]


@pytest.mark.asyncio
async def test_append_execution_skips_non_persisted_chat_session(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """append_execution should skip writes when chat session is not persisted."""
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    execution = _build_execution(
        execution_id="exec-missing-session",
        session_id=session_id,
        workflow_id=uuid.uuid4(),
        run_id="run-missing",
        event_id="evt-missing",
        started_at=now,
    )
    async with pg_uow:
        await pg_uow.workflow_execution_command.append_execution(
            user_id, execution, [_build_step(execution.execution_id, 0, now)]
        )
        await pg_uow.commit()

    async with pg_uow:
        records, cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert records == []
        assert cursor is None


@pytest.mark.asyncio
async def test_append_execution_rejects_cross_owner_session(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """append_execution should reject writes when session owner does not match."""
    owner_user_id = await create_committed_test_user(pg_uow)
    other_user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    execution = _build_execution(
        execution_id="exec-owner-mismatch",
        session_id=session_id,
        workflow_id=uuid.uuid4(),
        run_id="run-owner-mismatch",
        event_id="evt-owner-mismatch",
        started_at=now,
    )

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session_id, owner_user_id, now))
        with pytest.raises(ValueError, match="chat session does not belong to user"):
            await pg_uow.workflow_execution_command.append_execution(
                other_user_id,
                execution,
                [_build_step(execution.execution_id, 0, now)],
            )

    async with pg_uow:
        records, cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            owner_user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert records == []
        assert cursor is None


@pytest.mark.asyncio
async def test_append_execution_rejects_step_execution_id_mismatch(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """append_execution should reject steps belonging to another execution."""
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    execution = _build_execution(
        execution_id="exec-parent",
        session_id=session_id,
        workflow_id=uuid.uuid4(),
        run_id="run-step-mismatch",
        event_id="evt-step-mismatch",
        started_at=now,
    )

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        with pytest.raises(ValueError, match="step execution_id must match parent execution_id"):
            await pg_uow.workflow_execution_command.append_execution(
                user_id,
                execution,
                [_build_step("exec-child", 0, now)],
            )


@pytest.mark.asyncio
async def test_append_execution_reraises_non_idempotent_integrity_error(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """append_execution should re-raise integrity errors unrelated to natural-key idempotency."""
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    now = datetime.now(UTC)

    first = _build_execution(
        execution_id="exec-same-id",
        session_id=session_id,
        workflow_id=workflow_id,
        run_id="run-first",
        event_id="evt-first",
        started_at=now,
    )
    conflicting = _build_execution(
        execution_id="exec-same-id",
        session_id=session_id,
        workflow_id=workflow_id,
        run_id="run-second",
        event_id="evt-second",
        started_at=now + timedelta(seconds=1),
    )

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        await pg_uow.workflow_execution_command.append_execution(user_id, first, [_build_step("exec-same-id", 0, now)])
        await pg_uow.commit()

    async with pg_uow:
        with pytest.raises(IntegrityError):
            await pg_uow.workflow_execution_command.append_execution(
                user_id,
                conflicting,
                [_build_step("exec-same-id", 0, now + timedelta(seconds=1))],
            )


@pytest.mark.asyncio
async def test_list_execution_logs_owner_scope_and_keyset_cursor(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """list_execution_logs should enforce owner scope and stable keyset pagination."""
    user1 = await create_committed_test_user(pg_uow)
    user2 = await create_committed_test_user(pg_uow)
    session1 = uuid.uuid4()
    session2 = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session1, user1, now))
        await pg_uow.chat_session_command.create_session(_build_session(session2, user2, now))

        exec_latest = _build_execution(
            execution_id="exec-u1-new",
            session_id=session1,
            workflow_id=uuid.uuid4(),
            run_id="shared-run",
            event_id="evt-2",
            started_at=now,
        )
        exec_old = _build_execution(
            execution_id="exec-u1-old",
            session_id=session1,
            workflow_id=uuid.uuid4(),
            run_id="shared-run",
            event_id="evt-1",
            started_at=now - timedelta(minutes=2),
        )
        exec_other_owner = _build_execution(
            execution_id="exec-u2",
            session_id=session2,
            workflow_id=uuid.uuid4(),
            run_id="shared-run",
            event_id="evt-3",
            started_at=now - timedelta(minutes=1),
        )

        await pg_uow.workflow_execution_command.append_execution(
            user1, exec_latest, [_build_step(exec_latest.execution_id, 0, now)]
        )
        await pg_uow.workflow_execution_command.append_execution(
            user1, exec_old, [_build_step(exec_old.execution_id, 0, now - timedelta(minutes=2))]
        )
        await pg_uow.workflow_execution_command.append_execution(
            user2, exec_other_owner, [_build_step(exec_other_owner.execution_id, 0, now - timedelta(minutes=1))]
        )
        await pg_uow.commit()

    async with pg_uow:
        first_page, first_cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user1,
            ExecutionLogQuery(run_id="shared-run", limit=1),
        )
        assert [record.execution_id for record in first_page] == ["exec-u1-new"]
        assert first_cursor is not None

        second_page, second_cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user1,
            ExecutionLogQuery(run_id="shared-run", limit=1, cursor=first_cursor),
        )
        assert [record.execution_id for record in second_page] == ["exec-u1-old"]
        assert second_cursor is None

        steps = await pg_uow.workflow_execution_query.list_step_records(
            user1, [first_page[0].execution_id, second_page[0].execution_id]
        )
        assert [step.execution_id for step in steps] == ["exec-u1-new", "exec-u1-old"]
        other_owner_steps = await pg_uow.workflow_execution_query.list_step_records(
            user2,
            [first_page[0].execution_id, second_page[0].execution_id],
        )
        assert other_owner_steps == []


@pytest.mark.asyncio
async def test_list_execution_logs_applies_all_supported_filters(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """list_execution_logs should apply workflow, trigger, emission, and status filters."""
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    other_workflow_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))

        matching = _build_execution(
            execution_id="exec-match",
            session_id=session_id,
            workflow_id=workflow_id,
            run_id="run-filter",
            event_id="evt-match",
            started_at=now,
            emission_index=3,
        ).model_copy(
            update={
                "trigger": WorkflowTriggerType.CHAT_USER_MESSAGE_SUBMITTED,
                "status": WorkflowExecutionStatus.FAILED,
                "error_code": ChatErrorCode.GENERAL,
            }
        )
        wrong_workflow = _build_execution(
            execution_id="exec-wrong-workflow",
            session_id=session_id,
            workflow_id=other_workflow_id,
            run_id="run-filter",
            event_id="evt-other-workflow",
            started_at=now - timedelta(seconds=1),
            emission_index=3,
        ).model_copy(
            update={
                "trigger": WorkflowTriggerType.CHAT_USER_MESSAGE_SUBMITTED,
                "status": WorkflowExecutionStatus.FAILED,
                "error_code": ChatErrorCode.GENERAL,
            }
        )
        wrong_trigger = _build_execution(
            execution_id="exec-wrong-trigger",
            session_id=session_id,
            workflow_id=workflow_id,
            run_id="run-filter",
            event_id="evt-other-trigger",
            started_at=now - timedelta(seconds=2),
            emission_index=3,
        ).model_copy(
            update={
                "status": WorkflowExecutionStatus.FAILED,
                "error_code": ChatErrorCode.GENERAL,
            }
        )
        wrong_emission = _build_execution(
            execution_id="exec-wrong-emission",
            session_id=session_id,
            workflow_id=workflow_id,
            run_id="run-filter",
            event_id="evt-other-emission",
            started_at=now - timedelta(seconds=3),
            emission_index=1,
        ).model_copy(
            update={
                "trigger": WorkflowTriggerType.CHAT_USER_MESSAGE_SUBMITTED,
                "status": WorkflowExecutionStatus.FAILED,
                "error_code": ChatErrorCode.GENERAL,
            }
        )
        wrong_status = _build_execution(
            execution_id="exec-wrong-status",
            session_id=session_id,
            workflow_id=workflow_id,
            run_id="run-filter",
            event_id="evt-other-status",
            started_at=now - timedelta(seconds=4),
            emission_index=3,
        ).model_copy(update={"trigger": WorkflowTriggerType.CHAT_USER_MESSAGE_SUBMITTED})

        for execution in (matching, wrong_workflow, wrong_trigger, wrong_emission, wrong_status):
            await pg_uow.workflow_execution_command.append_execution(
                user_id,
                execution,
                [_build_step(execution.execution_id, 0, execution.started_at)],
            )
        await pg_uow.commit()

    async with pg_uow:
        records, cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(
                session_id=session_id,
                run_id="run-filter",
                workflow_id=workflow_id,
                trigger=WorkflowTriggerType.CHAT_USER_MESSAGE_SUBMITTED,
                emission_index=3,
                status=WorkflowExecutionStatus.FAILED,
                limit=10,
            ),
        )

    assert [record.execution_id for record in records] == ["exec-match"]
    assert cursor is None


@pytest.mark.asyncio
async def test_list_step_records_returns_empty_for_empty_execution_ids(pg_uow: SqlAlchemyUnitOfWork) -> None:
    async with pg_uow:
        steps = await pg_uow.workflow_execution_query.list_step_records(uuid.uuid4(), [])

    assert steps == []
