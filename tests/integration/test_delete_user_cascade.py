"""Integration tests for user deletion cascade behaviour.

Verifies that deleting a user with dependent data succeeds without FK
violations and that all owned rows are removed by ON DELETE CASCADE.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStatus
from filomesa.infrastructure.database.auth_models import RefreshSession
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.user_models import ApiKey, User, UserSetting, UserWorkflow
from filomesa.infrastructure.database.workflow_models import WorkflowExecution, WorkflowExecutionStep


async def _create_user(db_session: AsyncSession) -> User:
    user = User(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"u_{uuid.uuid4().hex[:8]}@example.com",
        role=UserRole.USER,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


async def _create_session_with_message(db_session: AsyncSession, user_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(session)
    await db_session.flush()

    message = ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[{"type": "text", "text": "hello"}],
        text_content="hello",
        created_at=datetime.now(UTC),
    )
    db_session.add(message)
    await db_session.flush()
    return session_id, message_id


async def _create_workflow_execution_history(db_session: AsyncSession, session_id: uuid.UUID) -> str:
    execution_id = f"exec-{uuid.uuid4().hex}"
    now = datetime.now(UTC)
    execution = WorkflowExecution(
        execution_id=execution_id,
        session_id=session_id,
        run_id=f"run-{uuid.uuid4().hex}",
        workflow_id=uuid.uuid4(),
        event_id=f"event-{uuid.uuid4().hex}",
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=0,
        status=WorkflowExecutionStatus.COMPLETED,
        started_at=now,
        ended_at=now,
        summary={"ok": True},
    )
    db_session.add(execution)
    await db_session.flush()

    step = WorkflowExecutionStep(
        execution_id=execution_id,
        step_index=0,
        step_id="step-0",
        step_type=WorkflowStepType.NOTIFY_USER,
        control=WorkflowControl.CONTINUE,
        started_at=now,
        ended_at=now,
    )
    db_session.add(step)
    await db_session.flush()
    return execution_id


@pytest.mark.asyncio
async def test_delete_user_cascades_to_session_owned_data(db_session: AsyncSession) -> None:
    """Deleting a user removes sessions, messages, and workflow history via CASCADE."""
    user = await _create_user(db_session)
    assert user.id is not None
    user_id = user.id

    session_id, message_id = await _create_session_with_message(db_session, user_id)
    execution_id = await _create_workflow_execution_history(db_session, session_id)

    await db_session.delete(user)
    await db_session.flush()

    assert (
        await db_session.execute(select(ChatSession).where(ChatSession.id == session_id))
    ).scalar_one_or_none() is None
    assert (
        await db_session.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    ).scalar_one_or_none() is None
    assert (
        await db_session.execute(select(WorkflowExecution).where(WorkflowExecution.execution_id == execution_id))
    ).scalar_one_or_none() is None
    assert (
        await db_session.execute(
            select(WorkflowExecutionStep).where(WorkflowExecutionStep.execution_id == execution_id)
        )
    ).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_session_cascades_to_messages_and_workflow_history(db_session: AsyncSession) -> None:
    """Deleting a session directly removes its messages and workflow history via CASCADE."""
    user = await _create_user(db_session)
    assert user.id is not None

    session_id, message_id = await _create_session_with_message(db_session, user.id)
    execution_id = await _create_workflow_execution_history(db_session, session_id)
    session = (await db_session.execute(select(ChatSession).where(ChatSession.id == session_id))).scalar_one()

    await db_session.delete(session)
    await db_session.flush()

    assert (
        await db_session.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    ).scalar_one_or_none() is None
    assert (
        await db_session.execute(select(WorkflowExecution).where(WorkflowExecution.execution_id == execution_id))
    ).scalar_one_or_none() is None
    assert (
        await db_session.execute(
            select(WorkflowExecutionStep).where(WorkflowExecutionStep.execution_id == execution_id)
        )
    ).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_user_cascades_to_settings(db_session: AsyncSession) -> None:
    """Deleting a user removes their settings via CASCADE."""
    user = await _create_user(db_session)
    assert user.id is not None

    pref = UserSetting(user_id=user.id, settings_json="{}")
    db_session.add(pref)
    await db_session.flush()

    await db_session.delete(user)
    await db_session.flush()

    result = await db_session.execute(select(UserSetting).where(UserSetting.user_id == user.id))
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_user_cascades_to_workflows(db_session: AsyncSession) -> None:
    """Deleting a user removes their workflows via CASCADE."""
    user = await _create_user(db_session)
    assert user.id is not None

    wf = UserWorkflow(
        id=uuid.uuid4(),
        user_id=user.id,
        workflow_json="{}",
        enabled=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db_session.add(wf)
    await db_session.flush()

    await db_session.delete(user)
    await db_session.flush()

    assert (await db_session.execute(select(UserWorkflow).where(UserWorkflow.id == wf.id))).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_user_cascades_to_api_keys(db_session: AsyncSession) -> None:
    """Deleting a user removes their API keys via CASCADE."""
    user = await _create_user(db_session)
    assert user.id is not None

    key = ApiKey(
        id=uuid.uuid4(),
        created_by=user.id,
        name="test-key",
        key_hash="hash_" + uuid.uuid4().hex,
        scope=UserRole.USER,
        is_active=True,
        created_at=datetime.now(UTC),
    )
    db_session.add(key)
    await db_session.flush()

    await db_session.delete(user)
    await db_session.flush()

    assert (await db_session.execute(select(ApiKey).where(ApiKey.id == key.id))).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_user_cascades_to_refresh_sessions(db_session: AsyncSession) -> None:
    """Deleting a user removes their refresh sessions via CASCADE."""
    user = await _create_user(db_session)
    assert user.id is not None

    rs = RefreshSession(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash="h_" + uuid.uuid4().hex,
        token_family_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        created_at=datetime.now(UTC),
    )
    db_session.add(rs)
    await db_session.flush()

    await db_session.delete(user)
    await db_session.flush()

    assert (
        await db_session.execute(select(RefreshSession).where(RefreshSession.id == rs.id))
    ).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_session_with_parent_child_messages(db_session: AsyncSession) -> None:
    """Deleting a session removes messages even when parent_chat_message_id forms a tree."""
    user = await _create_user(db_session)
    assert user.id is not None
    user_id = user.id

    session = ChatSession(
        id=uuid.uuid4(),
        user_id=user_id,
        title="Tree",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(session)
    await db_session.flush()
    session_id = session.id
    assert session_id is not None

    parent_id = uuid.uuid4()
    child_id = uuid.uuid4()

    parent = ChatMessage(
        id=parent_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[{"type": "text", "text": "parent"}],
        text_content="parent",
        created_at=datetime.now(UTC),
    )
    child = ChatMessage(
        id=child_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[{"type": "text", "text": "child"}],
        text_content="child",
        parent_chat_message_id=parent_id,
        created_at=datetime.now(UTC),
    )
    db_session.add(parent)
    db_session.add(child)
    await db_session.flush()

    # Deleting parent first must not raise FK violation (ON DELETE SET NULL on child)
    await db_session.delete(parent)
    await db_session.flush()

    result = await db_session.execute(
        select(ChatMessage).where(ChatMessage.id == child_id).execution_options(populate_existing=True)
    )
    refreshed_child = result.scalar_one_or_none()
    assert refreshed_child is not None
    assert refreshed_child.parent_chat_message_id is None
