"""Bulk child-row delete regressions for session-owned messages and workflow history."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import event, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStatus
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.models import (
    ChatMessage,
    ChatSession,
    User,
    WorkflowExecution,
    WorkflowExecutionStep,
)
from filomesa.infrastructure.database.repositories.chat_session_helpers import (
    delete_execution_history_for_session,
    delete_session_messages_and_history,
    delete_user_sessions_and_history,
)

NOW = datetime(2030, 1, 1, tzinfo=UTC)
# Fixed expectation: settlement, action, message, step and execution deletes.
EXPECTED_SESSION_DELETE_STATEMENTS = 5
# Fixed expectation: step and execution deletes.
EXPECTED_HISTORY_DELETE_STATEMENTS = 2
# Fixed expectation: two lock selects plus the session delete statements.
EXPECTED_PER_SESSION_USER_DELETE_STATEMENTS = 2 + EXPECTED_SESSION_DELETE_STATEMENTS


async def _make_user(db: AsyncSession) -> uuid.UUID:
    tag = uuid.uuid4().hex[:8]
    user = User(id=uuid.uuid4(), username=f"u_{tag}", email=f"u_{tag}@example.com", role=UserRole.USER, is_active=True)
    db.add(user)
    await db.flush()
    assert user.id is not None
    return user.id


async def _make_session(db: AsyncSession, user_id: uuid.UUID) -> uuid.UUID:
    session = ChatSession(id=uuid.uuid4(), user_id=user_id, title="s", created_at=NOW, last_activity=NOW)
    db.add(session)
    await db.flush()
    assert session.id is not None
    return session.id


async def _populate(
    db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID, *, messages: int, executions: int
) -> tuple[list[uuid.UUID], list[str]]:
    message_ids = [uuid.uuid4() for _ in range(messages)]
    for index, message_id in enumerate(message_ids):
        db.add(
            ChatMessage(
                id=message_id,
                session_id=session_id,
                user_id=user_id,
                role=MessageRole.USER,
                parts=[{"type": "text", "text": f"m{index}"}],
                text_content=f"m{index}",
                deleted_source_message_id=uuid.uuid4(),
                created_at=NOW,
            )
        )
    tag = uuid.uuid4().hex[:8]
    execution_ids = [f"exec-{tag}-{index}" for index in range(executions)]
    for index, execution_id in enumerate(execution_ids):
        db.add(
            WorkflowExecution(
                execution_id=execution_id,
                session_id=session_id,
                run_id=f"run-{tag}",
                workflow_id=uuid.uuid4(),
                event_id=f"evt-{tag}-{index}",
                trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
                emission_index=0,
                status=WorkflowExecutionStatus.COMPLETED,
                started_at=NOW,
                ended_at=NOW + timedelta(seconds=1),
                summary={"ok": True},
            )
        )
    await db.flush()
    for execution_id in execution_ids:
        for step_index in range(2):
            db.add(
                WorkflowExecutionStep(
                    execution_id=execution_id,
                    step_index=step_index,
                    step_id=f"step-{step_index}",
                    step_type=WorkflowStepType.NOTIFY_USER,
                    control=WorkflowControl.CONTINUE,
                    started_at=NOW,
                    ended_at=NOW + timedelta(seconds=1),
                )
            )
    await db.flush()
    return message_ids, execution_ids


def _record_statements(db: AsyncSession) -> list[str]:
    statements: list[str] = []

    def _record(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        statements.append(statement)

    event.listen(db.sync_session.get_bind(), "before_cursor_execute", _record)
    return statements


async def _count(db: AsyncSession, model: Any, column: Any, values: Any) -> int:
    stmt = select(func.count()).select_from(model).where(column.in_(values))
    return int((await db.execute(stmt)).scalar_one())


async def _delete_statement_count(db: AsyncSession, *, messages: int, executions: int) -> int:
    user_id = await _make_user(db)
    session_id = await _make_session(db, user_id)
    await _populate(db, user_id, session_id, messages=messages, executions=executions)
    statements = _record_statements(db)
    await delete_session_messages_and_history(db, session_id)
    return len(statements)


@pytest.mark.asyncio
async def test_session_delete_statement_count_is_independent_of_row_counts(db_session: AsyncSession) -> None:
    small = await _delete_statement_count(db_session, messages=1, executions=1)
    large = await _delete_statement_count(db_session, messages=7, executions=5)
    assert small == EXPECTED_SESSION_DELETE_STATEMENTS
    assert large == EXPECTED_SESSION_DELETE_STATEMENTS


@pytest.mark.asyncio
async def test_execution_history_delete_statement_count_is_independent_of_row_counts(db_session: AsyncSession) -> None:
    counts: list[int] = []
    for executions in (1, 6):
        user_id = await _make_user(db_session)
        session_id = await _make_session(db_session, user_id)
        await _populate(db_session, user_id, session_id, messages=0, executions=executions)
        statements = _record_statements(db_session)
        await delete_execution_history_for_session(db_session, session_id)
        counts.append(len(statements))
    assert counts == [EXPECTED_HISTORY_DELETE_STATEMENTS, EXPECTED_HISTORY_DELETE_STATEMENTS]


@pytest.mark.asyncio
async def test_session_delete_removes_only_target_rows_and_media_links(db_session: AsyncSession) -> None:
    user_id = await _make_user(db_session)
    target = await _make_session(db_session, user_id)
    other = await _make_session(db_session, user_id)
    target_messages, target_execs = await _populate(db_session, user_id, target, messages=3, executions=2)
    other_messages, other_execs = await _populate(db_session, user_id, other, messages=2, executions=2)

    asset_id = uuid.uuid4()
    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="a.jpg",
            source_size_bytes=4,
            created_at=NOW,
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=f"k/{asset_id}",
            content_type="image/jpeg",
            size_bytes=4,
        )
    )
    await db_session.flush()
    for message_id in (target_messages[0], other_messages[0]):
        db_session.add(
            ChatMessageMediaAssetModel(chat_message_id=message_id, part_id=uuid.uuid4(), media_asset_id=asset_id)
        )
    await db_session.flush()

    # Rows loaded before the bulk delete must not linger in the identity map.
    loaded = (await db_session.execute(select(ChatMessage).where(ChatMessage.session_id == target))).scalars().all()
    assert len(loaded) == 3

    await delete_session_messages_and_history(db_session, target)

    assert await _count(db_session, ChatMessage, ChatMessage.id, target_messages) == 0
    assert await _count(db_session, WorkflowExecution, WorkflowExecution.execution_id, target_execs) == 0
    assert await _count(db_session, WorkflowExecutionStep, WorkflowExecutionStep.execution_id, target_execs) == 0
    assert await _count(db_session, ChatMessage, ChatMessage.id, other_messages) == 2
    assert await _count(db_session, WorkflowExecution, WorkflowExecution.execution_id, other_execs) == 2
    assert await _count(db_session, WorkflowExecutionStep, WorkflowExecutionStep.execution_id, other_execs) == 4
    links = (await db_session.execute(select(ChatMessageMediaAssetModel.chat_message_id))).scalars().all()
    assert set(links) >= {other_messages[0]}
    assert target_messages[0] not in links
    assert (await db_session.execute(select(MediaAssetModel.id).where(MediaAssetModel.id == asset_id))).scalar_one()
    assert all(message not in db_session for message in loaded)


@pytest.mark.asyncio
async def test_user_delete_statement_count_is_independent_of_row_counts(db_session: AsyncSession) -> None:
    counts: list[int] = []
    sessions = 2
    for messages, executions in ((1, 1), (6, 4)):
        user_id = await _make_user(db_session)
        for _ in range(sessions):
            session_id = await _make_session(db_session, user_id)
            await _populate(db_session, user_id, session_id, messages=messages, executions=executions)
        statements = _record_statements(db_session)
        await delete_user_sessions_and_history(db_session, user_id)
        counts.append(len(statements))
    # One session-id select, then a fixed number of statements per session.
    expected = 1 + sessions * EXPECTED_PER_SESSION_USER_DELETE_STATEMENTS
    assert counts == [expected, expected]
