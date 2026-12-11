"""Integration coverage for chat session delete cascade ordering."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStatus
from filomesa.infrastructure.database.models import WorkflowExecution as InfraWorkflowExecution
from filomesa.infrastructure.database.models import WorkflowExecutionStep as InfraWorkflowExecutionStep
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.user import UserRepository
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.asyncio
async def test_delete_session_for_user_cascades_selected_leaf_settlement_before_message_delete(
    db_session: AsyncSession,
) -> None:
    """Deleting a selected-leaf session must not let message FK cleanup violate settlement shape."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    execution_id = f"exec-selected-leaf-delete-{uuid.uuid4().hex}"

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Selected leaf delete",
            created_at=now,
            last_activity=now,
        )
    )
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            message_id,
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="Delete selected leaf",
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
    db_session.add(
        InfraWorkflowExecution(
            execution_id=execution_id,
            session_id=session_id,
            run_id="run-selected-leaf-delete",
            workflow_id=uuid.uuid4(),
            event_id="event-selected-leaf-delete",
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=0,
            status=WorkflowExecutionStatus.COMPLETED,
            started_at=now,
            ended_at=now,
            error_code=None,
            summary={},
        )
    )
    db_session.add(
        InfraWorkflowExecutionStep(
            execution_id=execution_id,
            step_index=0,
            step_id="step-selected-leaf-delete",
            step_type=WorkflowStepType.NOTIFY_USER,
            control=WorkflowControl.CONTINUE,
            started_at=now,
            ended_at=now,
            error_code=None,
        )
    )
    await db_session.flush()

    deleted = await session_repo.delete_session_for_user(user_id, session_id, expected_revision=1)
    await db_session.flush()

    assert deleted is True
    assert await _count_session_rows(db_session, "chat_sessions", session_id) == 0
    assert await _count_session_rows(db_session, "chat_messages", session_id) == 0
    assert await _count_session_rows(db_session, "chat_session_settlements", session_id) == 0
    assert await _count_session_rows(db_session, "workflow_executions", session_id) == 0
    assert await _count_session_rows(db_session, "durable_chat_actions", session_id) == 0
    step_count = (
        await db_session.execute(
            text("SELECT count(*) FROM workflow_execution_steps WHERE execution_id = :execution_id"),
            {"execution_id": execution_id},
        )
    ).scalar_one()
    assert step_count == 0


@pytest.mark.asyncio
async def test_delete_user_cascades_selected_leaf_settlement_before_message_delete(
    db_session: AsyncSession,
) -> None:
    """Deleting a user must use the safe session cleanup order for settled sessions."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_repo = UserRepository(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Selected leaf user delete",
            created_at=now,
            last_activity=now,
        )
    )
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            message_id,
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="Delete selected leaf with user",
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

    assert await user_repo.delete_user(user_id) is True
    await db_session.flush()

    assert await _count_session_rows(db_session, "chat_sessions", session_id) == 0
    assert await _count_session_rows(db_session, "chat_messages", session_id) == 0
    assert await _count_session_rows(db_session, "chat_session_settlements", session_id) == 0


async def _count_session_rows(db_session: AsyncSession, table: str, session_id: uuid.UUID) -> int:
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
