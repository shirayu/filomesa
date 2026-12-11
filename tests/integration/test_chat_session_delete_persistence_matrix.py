"""Session delete persistence matrix for DB-owned runtime shapes."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import pytest
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    SessionId,
    SessionRevision,
    UserId,
    WriteEpochId,
)
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStatus
from filomesa.infrastructure.database.models import WorkflowExecution as InfraWorkflowExecution
from filomesa.infrastructure.database.models import WorkflowExecutionStep as InfraWorkflowExecutionStep
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.factories import (
    make_action_fence,
    make_session_revision,
)
from tests.integration.conftest import build_test_message, build_test_session, create_test_user
from tests.integration.test_durable_action_lifecycle_matrix import _create_open_action, _insert_inactive_epoch


class MatrixCase(StrEnum):
    SETTLED_EMPTY = "settled-empty"
    SETTLED_SELECTED_LEAF = "settled-selected-leaf"
    UNSETTLED_ACTIVE_ACTION = "unsettled-active-action"
    CURRENT_EPOCH_ACTIVE_ACTION_DELETE = "current-epoch-active-action-delete"
    STALE_EPOCH_ACTIVE_ACTION_REJECT = "stale-epoch-active-action-reject"
    WORKFLOW_HISTORY_CASCADE = "workflow-history-cascade"


class DeleteSubject(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: UserId
    session_id: SessionId
    expected_revision: SessionRevision
    expected_deleted: bool
    message_count_after_reject: int
    settlement_count_after_reject: int
    action_id: ActionId | None = None
    execution_id: str | None = None
    stale_write_epoch_id: WriteEpochId | None = None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case_name",
    list(MatrixCase),
    ids=[case_name.value for case_name in MatrixCase],
)
async def test_delete_session_for_user_persistence_matrix(
    db_session: AsyncSession,
    postgres_test_database_url: str,
    case_name: MatrixCase,
) -> None:
    builders: dict[MatrixCase, Callable[[], Awaitable[DeleteSubject]]] = {
        MatrixCase.SETTLED_EMPTY: lambda: _create_settled_empty_subject(db_session),
        MatrixCase.SETTLED_SELECTED_LEAF: lambda: _create_settled_selected_leaf_subject(db_session),
        MatrixCase.UNSETTLED_ACTIVE_ACTION: lambda: _create_current_epoch_action_subject(db_session),
        MatrixCase.CURRENT_EPOCH_ACTIVE_ACTION_DELETE: lambda: _create_current_epoch_action_subject(
            db_session,
            with_workflow_history=True,
        ),
        MatrixCase.STALE_EPOCH_ACTIVE_ACTION_REJECT: lambda: _create_stale_epoch_action_subject(
            db_session,
            postgres_test_database_url,
        ),
        MatrixCase.WORKFLOW_HISTORY_CASCADE: lambda: _create_settled_empty_subject(
            db_session,
            with_workflow_history=True,
        ),
    }
    subject = await builders[case_name]()
    session_repository = ChatSessionRepositoryImpl(db_session)

    deleted = await session_repository.delete_session_for_user(
        subject.user_id,
        subject.session_id,
        expected_revision=subject.expected_revision,
    )
    await db_session.flush()

    assert deleted is subject.expected_deleted
    if subject.expected_deleted:
        await _assert_deleted_shape(db_session, subject)
    else:
        await _assert_rejected_shape(db_session, subject)


async def _create_settled_empty_subject(
    db_session: AsyncSession,
    *,
    with_workflow_history: bool = False,
) -> DeleteSubject:
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(
            session_id,
            user_id,
            title="delete matrix settled empty",
            created_at=now,
            last_activity=now,
        )
    )
    execution_id = await _add_workflow_history(db_session, session_id) if with_workflow_history else None
    await db_session.flush()
    return DeleteSubject(
        user_id=user_id,
        session_id=session_id,
        expected_revision=make_session_revision(1),
        expected_deleted=True,
        message_count_after_reject=0,
        settlement_count_after_reject=1,
        execution_id=execution_id,
    )


async def _create_settled_selected_leaf_subject(db_session: AsyncSession) -> DeleteSubject:
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    now = datetime.now(UTC)
    session_repository = ChatSessionRepositoryImpl(db_session)
    message_repository = ChatMessageRepositoryImpl(db_session)
    await session_repository.create_session(
        build_test_session(
            session_id,
            user_id,
            title="delete matrix selected leaf",
            created_at=now,
            last_activity=now,
        )
    )
    await message_repository.add_session_message(
        session_id,
        build_test_message(
            message_id,
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="selected leaf",
            created_at=now,
        ),
    )
    await db_session.flush()
    await db_session.execute(
        text(
            """
            UPDATE chat_session_settlements
            SET selection_kind = 'selected-leaf',
                selected_message_id = :message_id,
                updated_at = now()
            WHERE session_id = :session_id
            """
        ),
        {"session_id": session_id, "message_id": message_id},
    )
    await db_session.flush()
    return DeleteSubject(
        user_id=user_id,
        session_id=session_id,
        expected_revision=make_session_revision(1),
        expected_deleted=True,
        message_count_after_reject=1,
        settlement_count_after_reject=1,
    )


async def _create_current_epoch_action_subject(
    db_session: AsyncSession,
    *,
    with_workflow_history: bool = False,
) -> DeleteSubject:
    _, action, opened = await _create_open_action(db_session)
    execution_id = None
    if with_workflow_history:
        execution_id = await _add_workflow_history(
            db_session,
            action.session_id,
            action_id=action.action_id,
            action_write_epoch_id=opened.write_epoch_id,
        )
    await db_session.flush()
    return DeleteSubject(
        user_id=action.user_id,
        session_id=action.session_id,
        expected_revision=make_session_revision(2),
        expected_deleted=True,
        message_count_after_reject=1,
        settlement_count_after_reject=1,
        action_id=action.action_id,
        execution_id=execution_id,
    )


async def _create_stale_epoch_action_subject(
    db_session: AsyncSession,
    owner_database_url: str,
) -> DeleteSubject:
    _, action, _ = await _create_open_action(db_session)
    stale_write_epoch_id = await _insert_inactive_epoch(owner_database_url)
    await db_session.execute(
        text("UPDATE durable_chat_actions SET write_epoch_id = :epoch_id WHERE id = :action_id"),
        {"epoch_id": stale_write_epoch_id, "action_id": action.action_id},
    )
    await db_session.flush()
    return DeleteSubject(
        user_id=action.user_id,
        session_id=action.session_id,
        expected_revision=make_session_revision(2),
        expected_deleted=False,
        message_count_after_reject=1,
        settlement_count_after_reject=1,
        action_id=action.action_id,
        stale_write_epoch_id=stale_write_epoch_id,
    )


async def _add_workflow_history(
    db_session: AsyncSession,
    session_id: SessionId,
    *,
    action_id: ActionId | None = None,
    action_write_epoch_id: WriteEpochId | None = None,
) -> str:
    now = datetime.now(UTC)
    execution_id = f"exec-delete-matrix-{uuid.uuid4().hex}"
    db_session.add(
        InfraWorkflowExecution(
            execution_id=execution_id,
            session_id=session_id,
            run_id=f"run-{execution_id}",
            workflow_id=uuid.uuid4(),
            event_id=f"event-{execution_id}",
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=0,
            status=WorkflowExecutionStatus.COMPLETED,
            started_at=now,
            ended_at=now + timedelta(seconds=1),
            error_code=None,
            summary={},
            action_id=action_id,
            action_owner_id=uuid.uuid4() if action_id is not None else None,
            action_fence=make_action_fence(1) if action_id is not None else None,
            action_opened_revision=make_session_revision(2) if action_id is not None else None,
            action_lease_deadline=now + timedelta(seconds=30) if action_id is not None else None,
            action_write_epoch_id=action_write_epoch_id,
        )
    )
    db_session.add(
        InfraWorkflowExecutionStep(
            execution_id=execution_id,
            step_index=0,
            step_id=f"step-{execution_id}",
            step_type=WorkflowStepType.NOTIFY_USER,
            control=WorkflowControl.CONTINUE,
            started_at=now,
            ended_at=now + timedelta(seconds=1),
            error_code=None,
        )
    )
    return execution_id


async def _assert_deleted_shape(db_session: AsyncSession, subject: DeleteSubject) -> None:
    assert await _count_session_rows(db_session, "chat_sessions", subject.session_id) == 0
    assert await _count_session_rows(db_session, "chat_messages", subject.session_id) == 0
    assert await _count_session_rows(db_session, "chat_session_settlements", subject.session_id) == 0
    assert await _count_session_rows(db_session, "workflow_executions", subject.session_id) == 0
    assert await _count_session_rows(db_session, "durable_chat_actions", subject.session_id) == 0
    if subject.execution_id is not None:
        assert await _count_workflow_steps(db_session, subject.execution_id) == 0


async def _assert_rejected_shape(db_session: AsyncSession, subject: DeleteSubject) -> None:
    assert await _count_session_rows(db_session, "chat_sessions", subject.session_id) == 1
    assert (
        await _count_session_rows(db_session, "chat_messages", subject.session_id) == subject.message_count_after_reject
    )
    assert (
        await _count_session_rows(db_session, "chat_session_settlements", subject.session_id)
        == subject.settlement_count_after_reject
    )
    assert await _count_session_rows(db_session, "durable_chat_actions", subject.session_id) == 1
    if subject.action_id is not None and subject.stale_write_epoch_id is not None:
        write_epoch_id = (
            await db_session.execute(
                text("SELECT write_epoch_id FROM durable_chat_actions WHERE id = :action_id"),
                {"action_id": subject.action_id},
            )
        ).scalar_one()
        assert write_epoch_id == subject.stale_write_epoch_id


async def _count_session_rows(db_session: AsyncSession, table: str, session_id: SessionId) -> int:
    statement_by_table = {
        "chat_sessions": text("SELECT count(*) FROM chat_sessions WHERE id = :session_id"),
        "chat_messages": text("SELECT count(*) FROM chat_messages WHERE session_id = :session_id"),
        "chat_session_settlements": text(
            "SELECT count(*) FROM chat_session_settlements WHERE session_id = :session_id"
        ),
        "workflow_executions": text("SELECT count(*) FROM workflow_executions WHERE session_id = :session_id"),
        "durable_chat_actions": text("SELECT count(*) FROM durable_chat_actions WHERE session_id = :session_id"),
    }
    return int((await db_session.execute(statement_by_table[table], {"session_id": session_id})).scalar_one())


async def _count_workflow_steps(db_session: AsyncSession, execution_id: str) -> int:
    return int(
        (
            await db_session.execute(
                text("SELECT count(*) FROM workflow_execution_steps WHERE execution_id = :execution_id"),
                {"execution_id": execution_id},
            )
        ).scalar_one()
    )
