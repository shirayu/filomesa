"""Integration coverage for action-owned workflow execution appends."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    SessionRevision,
    WriteEpochId,
)
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    ExecutionLogQuery,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_write_epoch_id,
)
from tests.integration.test_helpers import create_committed_test_user


def _build_session(session_id: uuid.UUID, user_id: uuid.UUID, at: datetime) -> DomainChatSession:
    return DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="workflow action binding",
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
) -> WorkflowExecutionRecord:
    return WorkflowExecutionRecord(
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


def _build_step(execution_id: str, started_at: datetime) -> WorkflowExecutionStepRecord:
    return WorkflowExecutionStepRecord(
        execution_id=execution_id,
        step_index=0,
        step_id="step-0",
        step_type=WorkflowStepType.NOTIFY_USER,
        control=WorkflowControl.CONTINUE,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=None,
    )


def _active_session(uow: SqlAlchemyUnitOfWork) -> AsyncSession:
    session = uow._session
    if session is None:
        raise AssertionError("UnitOfWork session is not active")
    return session


async def _create_claimed_action(
    db_session: AsyncSession,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> tuple[ActionId, WriteEpochId, datetime]:
    action_id: ActionId = uuid.uuid4()
    epoch_id = make_write_epoch_id(
        (await db_session.execute(text("SELECT current_runtime_write_epoch_id()"))).scalar_one()
    )
    lease_deadline = datetime(2035, 1, 1, 12, 5, tzinfo=UTC)
    await db_session.execute(
        text(
            """
            INSERT INTO durable_chat_actions (
                id, request_correlation_id, session_id, user_id, kind, settlement_effect,
                target, target_digest, assistant_message_id, base_revision, opened_revision,
                fallback_selection_kind, fallback_message_id, state, claim_deadline,
                claim_owner_id, fence, lease_deadline, write_epoch_id, created_at, updated_at
            )
            VALUES (
                :action_id, :request_correlation_id, :session_id, :user_id, 'send',
                'history-blocking', '{}'::jsonb, :target_digest, :assistant_message_id, 1,
                2, 'empty', NULL, 'claimed', now() + INTERVAL '1 minute',
                :owner_id, 1, :lease_deadline, :write_epoch_id, now(), now()
            )
            """
        ),
        {
            "action_id": action_id,
            "request_correlation_id": uuid.uuid4(),
            "session_id": session_id,
            "user_id": user_id,
            "target_digest": "a" * 64,
            "assistant_message_id": uuid.uuid4(),
            "owner_id": owner_id,
            "lease_deadline": lease_deadline,
            "write_epoch_id": epoch_id,
        },
    )
    return action_id, epoch_id, lease_deadline


def _action_owned_command(
    *,
    action_id: ActionId,
    owner_id: ActionOwnerId,
    fence: ActionFence,
    opened_revision: SessionRevision,
    lease_deadline: datetime,
    write_epoch_id: WriteEpochId,
    execution: WorkflowExecutionRecord,
) -> ActionOwnedWorkflowExecutionAppend:
    return ActionOwnedWorkflowExecutionAppend(
        action_id=action_id,
        owner_id=owner_id,
        fence=fence,
        opened_revision=opened_revision,
        lease_deadline=lease_deadline,
        write_epoch_id=write_epoch_id,
        execution_record=execution,
        step_records=[_build_step(execution.execution_id, execution.started_at)],
    )


@pytest.mark.asyncio
async def test_append_action_owned_execution_persists_binding_without_public_projection(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    owner_id: ActionOwnerId = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        db_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        action_id, epoch_id, lease_deadline = await _create_claimed_action(
            db_session,
            user_id=user_id,
            session_id=session_id,
            owner_id=owner_id,
        )
        execution = _build_execution(
            execution_id="exec-action-owned",
            session_id=session_id,
            workflow_id=uuid.uuid4(),
            run_id="run-action-owned",
            event_id="evt-action-owned",
            started_at=now,
        )

        persisted = await pg_uow.workflow_execution_command.append_action_owned_execution(
            _action_owned_command(
                action_id=action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                lease_deadline=lease_deadline,
                write_epoch_id=epoch_id,
                execution=execution,
            )
        )
        await pg_uow.commit()

    assert persisted

    async with pg_uow:
        records, _ = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert [record.execution_id for record in records] == ["exec-action-owned"]
        assert (
            records[0]
            .model_dump()
            .keys()
            .isdisjoint(
                {
                    "action_id",
                    "action_owner_id",
                    "action_fence",
                    "action_opened_revision",
                    "action_lease_deadline",
                    "action_write_epoch_id",
                }
            )
        )

        binding = (
            (
                await _active_session(pg_uow).execute(
                    text(
                        """
                    SELECT action_id, action_owner_id, action_fence, action_opened_revision,
                           action_lease_deadline, action_write_epoch_id
                    FROM workflow_executions
                    WHERE execution_id = :execution_id
                    """
                    ),
                    {"execution_id": "exec-action-owned"},
                )
            )
            .mappings()
            .one()
        )

    assert binding["action_id"] == action_id
    assert binding["action_owner_id"] == owner_id
    assert binding["action_fence"] == 1
    assert binding["action_opened_revision"] == 2
    assert binding["action_lease_deadline"] == lease_deadline
    assert binding["action_write_epoch_id"] == epoch_id


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "wrong_field",
    ["action_id", "owner_id", "fence", "opened_revision", "lease_deadline", "write_epoch_id", "action_closed"],
)
async def test_append_action_owned_execution_rejects_wrong_or_closed_proof_without_effect(
    pg_uow: SqlAlchemyUnitOfWork,
    wrong_field: str,
) -> None:
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    owner_id: ActionOwnerId = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        db_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        action_id, epoch_id, lease_deadline = await _create_claimed_action(
            db_session,
            user_id=user_id,
            session_id=session_id,
            owner_id=owner_id,
        )
        if wrong_field == "action_closed":
            await db_session.execute(
                text(
                    """
                    UPDATE durable_chat_actions
                    SET state = 'closed',
                        terminal_result = '{}'::jsonb
                    WHERE id = :action_id
                    """
                ),
                {"action_id": action_id},
            )

        command = _action_owned_command(
            action_id=uuid.uuid4() if wrong_field == "action_id" else action_id,
            owner_id=uuid.uuid4() if wrong_field == "owner_id" else owner_id,
            fence=make_action_fence(2 if wrong_field == "fence" else 1),
            opened_revision=make_session_revision(3 if wrong_field == "opened_revision" else 2),
            lease_deadline=datetime(2030, 1, 1, tzinfo=UTC) if wrong_field == "lease_deadline" else lease_deadline,
            write_epoch_id=uuid.uuid4() if wrong_field == "write_epoch_id" else epoch_id,
            execution=_build_execution(
                execution_id=f"exec-reject-{wrong_field}",
                session_id=session_id,
                workflow_id=uuid.uuid4(),
                run_id=f"run-reject-{wrong_field}",
                event_id=f"evt-reject-{wrong_field}",
                started_at=now,
            ),
        )

        persisted = await pg_uow.workflow_execution_command.append_action_owned_execution(command)
        await pg_uow.commit()

    assert not persisted

    async with pg_uow:
        records, cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert records == []
        assert cursor is None


@pytest.mark.asyncio
async def test_append_execution_rejects_unbound_append_while_action_is_active(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    """Legacy unbound append must not persist while a durable action owns the session."""
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    owner_id: ActionOwnerId = uuid.uuid4()
    now = datetime.now(UTC)
    execution = _build_execution(
        execution_id="exec-active-action-unbound",
        session_id=session_id,
        workflow_id=uuid.uuid4(),
        run_id="run-active-action-unbound",
        event_id="evt-active-action-unbound",
        started_at=now,
    )

    async with pg_uow:
        db_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        await _create_claimed_action(
            db_session,
            user_id=user_id,
            session_id=session_id,
            owner_id=owner_id,
        )

        persisted = await pg_uow.workflow_execution_command.append_execution(
            user_id,
            execution,
            [_build_step(execution.execution_id, execution.started_at)],
        )
        await pg_uow.commit()

    assert not persisted

    async with pg_uow:
        records, cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        steps = await pg_uow.workflow_execution_query.list_step_records(user_id, [execution.execution_id])

    assert records == []
    assert cursor is None
    assert steps == []


@pytest.mark.asyncio
async def test_append_action_owned_execution_idempotent_only_for_same_binding(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    owner_id: ActionOwnerId = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        db_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
        action_id, epoch_id, lease_deadline = await _create_claimed_action(
            db_session,
            user_id=user_id,
            session_id=session_id,
            owner_id=owner_id,
        )
        first = _build_execution(
            execution_id="exec-action-dup-first",
            session_id=session_id,
            workflow_id=uuid.uuid4(),
            run_id="run-action-dup",
            event_id="evt-action-dup",
            started_at=now,
        )
        duplicate = first.model_copy(update={"execution_id": "exec-action-dup-second"})
        command = _action_owned_command(
            action_id=action_id,
            owner_id=owner_id,
            fence=make_action_fence(1),
            opened_revision=make_session_revision(2),
            lease_deadline=lease_deadline,
            write_epoch_id=epoch_id,
            execution=first,
        )

        assert await pg_uow.workflow_execution_command.append_action_owned_execution(command)
        assert await pg_uow.workflow_execution_command.append_action_owned_execution(
            _action_owned_command(
                action_id=action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                lease_deadline=lease_deadline,
                write_epoch_id=epoch_id,
                execution=duplicate,
            )
        )
        assert not await pg_uow.workflow_execution_command.append_action_owned_execution(
            _action_owned_command(
                action_id=action_id,
                owner_id=uuid.uuid4(),
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                lease_deadline=lease_deadline,
                write_epoch_id=epoch_id,
                execution=duplicate,
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        records, _ = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert [record.execution_id for record in records] == ["exec-action-dup-first"]
