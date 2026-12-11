"""Integration test for SearchChatMessagesUseCase.

Verifies that message search works correctly with the database.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.search_chat_messages import (
    SearchChatMessagesUseCase,
    SearchChatMessagesUseCaseRequest,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_search_messages_returns_matching_results(db_session: AsyncSession, db_user: User) -> None:
    """Test that searching messages returns matching results."""
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)

    async with uow:
        session = ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
        await uow.chat_session_command.create_session(session)

        message1 = make_text_message(
            MessageRole.USER, "Hello, how are you?", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        message1.created_at = datetime.now(UTC)
        message2 = make_text_message(
            MessageRole.ASSISTANT,
            "I am doing well, thank you!",
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
        )
        message2.created_at = datetime.now(UTC)
        message3 = make_text_message(
            MessageRole.USER,
            "What is the weather today?",
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
        )
        message3.created_at = datetime.now(UTC)

        await uow.chat_message_command.add_session_message(session_id, message1)
        await uow.chat_message_command.add_session_message(session_id, message2)
        await uow.chat_message_command.add_session_message(session_id, message3)
        await uow.commit()

    usecase = SearchChatMessagesUseCase(uow)
    request = SearchChatMessagesUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        query=["weather"],
    )
    result = await usecase.execute(request)

    assert result.total_count == 1
    assert len(result.messages) == 1
    assert "weather" in result.messages[0].text_content.lower()


@pytest.mark.asyncio
async def test_search_messages_with_role_filter(db_session: AsyncSession, db_user: User) -> None:
    """Test that searching messages with role filter works correctly."""
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)

    async with uow:
        session = ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
        await uow.chat_session_command.create_session(session)

        message1 = make_text_message(
            MessageRole.USER, "Hello assistant", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        message1.created_at = datetime.now(UTC)
        message2 = make_text_message(
            MessageRole.ASSISTANT, "Hello user", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        message2.created_at = datetime.now(UTC)

        await uow.chat_message_command.add_session_message(session_id, message1)
        await uow.chat_message_command.add_session_message(session_id, message2)
        await uow.commit()

    usecase = SearchChatMessagesUseCase(uow)
    request = SearchChatMessagesUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        query=["Hello"],
        role=MessageRole.USER,
    )
    result = await usecase.execute(request)

    assert result.total_count == 1
    assert len(result.messages) == 1
    assert result.messages[0].role == MessageRole.USER


@pytest.mark.asyncio
async def test_search_messages_with_special_characters(db_session: AsyncSession, db_user: User) -> None:
    """Ensure search works for non-ASCII and symbol-heavy queries."""
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)

    async with uow:
        session = ChatSession(
            id=session_id,
            user_id=user_id,
            title="Special chars",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
        await uow.chat_session_command.create_session(session)
        message_content = "magical calculation 1 + 1"
        msg = make_text_message(
            MessageRole.USER, message_content, message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        msg.created_at = datetime.now(UTC)
        await uow.chat_message_command.add_session_message(session_id, msg)
        await uow.commit()

    usecase = SearchChatMessagesUseCase(uow)
    unicode_request = SearchChatMessagesUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        query=["magical"],
    )
    unicode_result = await usecase.execute(unicode_request)
    assert unicode_result.total_count == 1
    assert any("magical" in message.text_content for message in unicode_result.messages)

    plus_request = SearchChatMessagesUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        query=["1", "+", "1"],
    )
    plus_result = await usecase.execute(plus_request)
    assert plus_result.total_count == 1
    assert any("1 + 1" in message.text_content for message in plus_result.messages)


@pytest.mark.asyncio
async def test_search_with_empty_query_raises_error(db_session: AsyncSession, db_user: User) -> None:
    """Test that searching with empty query raises error."""
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)

    async with uow:
        session = ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
        await uow.chat_session_command.create_session(session)
        await uow.commit()

    usecase = SearchChatMessagesUseCase(uow)
    request = SearchChatMessagesUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        query=[],
    )

    with pytest.raises(AppException):
        await usecase.execute(request)


@pytest.mark.asyncio
async def test_search_in_nonexistent_session_raises_error(
    db_session: AsyncSession,
) -> None:
    """Test that searching in non-existent session raises error."""
    user_id = uuid.uuid4()
    nonexistent_session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)

    usecase = SearchChatMessagesUseCase(uow)
    request = SearchChatMessagesUseCaseRequest(
        session_id=nonexistent_session_id,
        user_id=user_id,
        query=["test"],
    )

    with pytest.raises(AppException):
        await usecase.execute(request)
