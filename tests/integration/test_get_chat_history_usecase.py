"""Integration test for GetChatHistoryUseCase with real database."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.usecase.chat.get_chat_history import (
    GetChatHistoryUseCase,
    GetChatHistoryUseCaseRequest,
)
from tests.factories import make_typed_double
from tests.unit.stubs.message_factory import make_text_message


class _EmptyWorkflowExecutionQuery:
    async def list_execution_logs(self, user_id: uuid.UUID, query: Any) -> tuple[list[Any], None]:
        _ = user_id, query
        return [], None

    async def list_step_records(self, user_id: uuid.UUID, execution_ids: list[str]) -> list[Any]:
        _ = user_id, execution_ids
        return []


def _make_chat_history_uow(
    db_session: AsyncSession,
    session_repo: ChatSessionRepositoryImpl,
    message_repo: ChatMessageRepositoryImpl,
) -> UnitOfWorkInterface:
    durable_action = DurableActionRepositoryImpl(db_session)
    return make_typed_double(
        UnitOfWorkInterface,
        chat_session_query=session_repo,
        chat_message_query=message_repo,
        chat_message_list=message_repo,
        durable_action=durable_action,
        durable_action_query=durable_action,
        workflow_execution_query=_EmptyWorkflowExecutionQuery(),
    )


async def _mark_settled_leaf(db_session: AsyncSession, session_id: uuid.UUID, selected_message_id: uuid.UUID) -> None:
    await db_session.flush()
    await db_session.execute(
        text(
            """
            UPDATE chat_session_settlements
            SET
                status = 'settled',
                settled_revision = 1,
                settlement_generation = 2,
                selection_kind = :selection_kind,
                selected_message_id = :selected_message_id
            WHERE session_id = :session_id
            """
        ),
        {
            "session_id": session_id,
            "selection_kind": RuntimeSelectionKind.SELECTED_LEAF,
            "selected_message_id": selected_message_id,
        },
    )


@pytest.mark.asyncio
async def test_get_chat_history_with_real_database(db_session: AsyncSession, db_user: User) -> None:
    """Test GetChatHistoryUseCase with actual database integration."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Create test session
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Integration Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    await session_repo.create_session(domain_session)

    # Create message tree
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()
    msg3_id = uuid.uuid4()

    base_time = datetime.now(UTC)

    msg1 = make_text_message(
        DomainMessageRole.USER, "Hello", message_id=msg1_id, session_id=session_id, user_id=user_id
    )
    msg1.created_at = base_time

    msg2 = make_text_message(
        DomainMessageRole.ASSISTANT, "Hi there!", message_id=msg2_id, session_id=session_id, user_id=user_id
    )
    msg2.parent_chat_message_id = msg1_id
    msg2.created_at = base_time + timedelta(seconds=1)

    msg3 = make_text_message(
        DomainMessageRole.USER, "How are you?", message_id=msg3_id, session_id=session_id, user_id=user_id
    )
    msg3.parent_chat_message_id = msg2_id
    msg3.created_at = base_time + timedelta(seconds=2)

    saved_msg1 = await message_repo.add_session_message(session_id, msg1)
    saved_msg2 = await message_repo.add_session_message(session_id, msg2)
    saved_msg3 = await message_repo.add_session_message(session_id, msg3)
    assert saved_msg3.id is not None
    await _mark_settled_leaf(db_session, session_id, saved_msg3.id)

    # Execute use case
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        offset=0,
        limit=100,
        order="asc",
    )

    result = await use_case.execute(request)

    # Verify results
    assert result.session.id == session_id
    assert result.session.title == "Integration Test Session"
    assert len(result.messages) == 3
    assert result.messages[0].id == saved_msg1.id
    assert result.messages[0].parent_chat_message_id is None
    assert result.messages[1].id == saved_msg2.id
    assert result.messages[1].parent_chat_message_id == saved_msg1.id
    assert result.messages[2].id == saved_msg3.id
    assert result.messages[2].parent_chat_message_id == saved_msg2.id


@pytest.mark.asyncio
async def test_get_chat_history_session_not_found(db_session: AsyncSession) -> None:
    """Test GetChatHistoryUseCase when session does not exist."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Request history for non-existent session
    request = GetChatHistoryUseCaseRequest(
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        offset=0,
        limit=100,
        order="asc",
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_get_chat_history_access_denied(db_session: AsyncSession, db_user: User) -> None:
    """Test GetChatHistoryUseCase when user does not have access to session."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Create session for user1
    user1_id = db_user.id
    assert user1_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user1_id,
        title="User1's Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    await session_repo.create_session(domain_session)

    # Try to access as user2
    user2_id = uuid.uuid4()
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=user2_id,
        offset=0,
        limit=100,
        order="asc",
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_get_chat_history_with_metadata(db_session: AsyncSession, db_user: User) -> None:
    """Test GetChatHistoryUseCase preserves message metadata."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Create test session
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    await session_repo.create_session(domain_session)

    # Create message with metadata
    msg_id = uuid.uuid4()
    msg = make_text_message(
        DomainMessageRole.ASSISTANT, "Test message", message_id=msg_id, session_id=session_id, user_id=user_id
    )
    msg.generation_request = GenerationRequestSnapshot(model="gpt-4")
    msg.generation_result = GenerationResult(
        token_usage=TokenUsage(total_tokens=100, completion_tokens=50, prompt_tokens=50)
    )
    msg.created_at = datetime.now(UTC)

    saved_msg = await message_repo.add_session_message(session_id, msg)
    assert saved_msg.id is not None
    await _mark_settled_leaf(db_session, session_id, saved_msg.id)

    # Execute use case
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        offset=0,
        limit=100,
        order="asc",
    )

    result = await use_case.execute(request)

    # Verify metadata is preserved
    assert len(result.messages) == 1
    assert result.messages[0].generation_request is not None
    assert result.messages[0].generation_request.model == "gpt-4"
    assert result.messages[0].generation_result is not None
    assert result.messages[0].generation_result.token_usage is not None
    assert result.messages[0].generation_result.token_usage.total_tokens == 100


@pytest.mark.asyncio
async def test_get_chat_history_with_branches(db_session: AsyncSession, db_user: User) -> None:
    """Test GetChatHistoryUseCase returns all messages including branches."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Create test session
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    await session_repo.create_session(domain_session)

    # Create message tree with branches:
    # msg1 -> msg2 -> msg3
    #      -> msg4 (branch)
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()
    msg3_id = uuid.uuid4()
    msg4_id = uuid.uuid4()

    base_time = datetime.now(UTC)

    msg1 = make_text_message(
        DomainMessageRole.USER, "Hello", message_id=msg1_id, session_id=session_id, user_id=user_id
    )
    msg1.parent_chat_message_id = None
    msg1.created_at = base_time

    msg2 = make_text_message(
        DomainMessageRole.ASSISTANT, "Hi there!", message_id=msg2_id, session_id=session_id, user_id=user_id
    )
    msg2.parent_chat_message_id = msg1_id
    msg2.created_at = base_time + timedelta(seconds=1)

    msg3 = make_text_message(
        DomainMessageRole.USER, "How are you?", message_id=msg3_id, session_id=session_id, user_id=user_id
    )
    msg3.parent_chat_message_id = msg2_id
    msg3.created_at = base_time + timedelta(seconds=2)

    msg4 = make_text_message(
        DomainMessageRole.ASSISTANT, "Alternative response", message_id=msg4_id, session_id=session_id, user_id=user_id
    )
    msg4.parent_chat_message_id = msg1_id
    msg4.created_at = base_time + timedelta(seconds=3)

    saved_msg1 = await message_repo.add_session_message(session_id, msg1)
    saved_msg2 = await message_repo.add_session_message(session_id, msg2)
    saved_msg3 = await message_repo.add_session_message(session_id, msg3)
    saved_msg4 = await message_repo.add_session_message(session_id, msg4)
    assert saved_msg3.id is not None
    await _mark_settled_leaf(db_session, session_id, saved_msg3.id)

    # Execute use case
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        offset=0,
        limit=100,
        order="asc",
    )

    result = await use_case.execute(request)

    # Should return all 4 messages including branch
    assert len(result.messages) == 4
    message_ids = [m.id for m in result.messages]
    assert saved_msg1.id in message_ids
    assert saved_msg2.id in message_ids
    assert saved_msg3.id in message_ids
    assert saved_msg4.id in message_ids


@pytest.mark.asyncio
async def test_get_chat_history_empty_session(db_session: AsyncSession, db_user: User) -> None:
    """Test GetChatHistoryUseCase with empty session (no messages)."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Create empty session
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Empty Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    await session_repo.create_session(domain_session)

    # Execute use case
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        offset=0,
        limit=100,
        order="asc",
    )

    result = await use_case.execute(request)

    # Should return empty messages list
    assert result.session.id == session_id
    assert len(result.messages) == 0


@pytest.mark.asyncio
async def test_get_chat_history_descending_order(db_session: AsyncSession, db_user: User) -> None:
    """Test GetChatHistoryUseCase with descending order."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    use_case = GetChatHistoryUseCase(
        uow=_make_chat_history_uow(db_session, session_repo, message_repo),
    )

    # Create test session
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    domain_session = DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    await session_repo.create_session(domain_session)

    # Create messages
    msg_ids = [uuid.uuid4() for _ in range(3)]
    base_time = datetime.now(UTC)

    saved_ids: list[uuid.UUID] = []
    for i, msg_id in enumerate(msg_ids):
        msg = make_text_message(
            DomainMessageRole.USER, f"Message {i}", message_id=msg_id, session_id=session_id, user_id=user_id
        )
        msg.created_at = base_time + timedelta(seconds=i)
        saved_msg = await message_repo.add_session_message(session_id, msg)
        assert saved_msg.id is not None
        saved_ids.append(saved_msg.id)
    await _mark_settled_leaf(db_session, session_id, saved_ids[-1])

    # Execute use case with descending order
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        offset=0,
        limit=100,
        order="desc",
    )

    result = await use_case.execute(request)

    # Messages should be in reverse order
    assert len(result.messages) == 3
    assert [m.id for m in result.messages] == list(reversed(saved_ids))
