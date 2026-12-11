"""Integration test for ChatMessageRepositoryImpl.list_session_messages with real database."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_list_session_messages_returns_flat_format(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages returns messages in flat format with parent_chat_message_id."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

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

    # Create message tree: msg1 -> msg2 -> msg3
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
    msg2.created_at = base_time + timedelta(seconds=1)
    msg2.parent_chat_message_id = msg1_id

    msg3 = make_text_message(
        DomainMessageRole.USER, "How are you?", message_id=msg3_id, session_id=session_id, user_id=user_id
    )
    msg3.created_at = base_time + timedelta(seconds=2)
    msg3.parent_chat_message_id = msg2_id

    await message_repo.add_session_message(session_id, msg1)
    await message_repo.add_session_message(session_id, msg2)
    await message_repo.add_session_message(session_id, msg3)

    # Test list_session_messages
    messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=None,
        order="asc",
    )

    # Verify flat format with parent_chat_message_id
    assert len(messages) == 3
    assert messages[0].id == msg1_id
    assert messages[0].parent_chat_message_id is None
    assert messages[1].id == msg2_id
    assert messages[1].parent_chat_message_id == msg1_id
    assert messages[2].id == msg3_id
    assert messages[2].parent_chat_message_id == msg2_id


@pytest.mark.asyncio
async def test_list_session_messages_ordering(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages respects order parameter (asc/desc)."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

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

    # Create messages with different timestamps
    msg_ids = [uuid.uuid4() for _ in range(3)]
    base_time = datetime.now(UTC)

    for i, msg_id in enumerate(msg_ids):
        msg = make_text_message(
            DomainMessageRole.USER, f"Message {i}", message_id=msg_id, session_id=session_id, user_id=user_id
        )
        msg.created_at = base_time + timedelta(seconds=i)
        await message_repo.add_session_message(session_id, msg)

    # Test ascending order
    asc_messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=None,
        order="asc",
    )
    assert len(asc_messages) == 3
    assert [m.id for m in asc_messages] == msg_ids

    # Test descending order
    desc_messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=None,
        order="desc",
    )
    assert len(desc_messages) == 3
    assert [m.id for m in desc_messages] == list(reversed(msg_ids))


@pytest.mark.asyncio
async def test_list_session_messages_pagination(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages respects offset and limit parameters."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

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

    # Create 5 messages
    msg_ids = [uuid.uuid4() for _ in range(5)]
    base_time = datetime.now(UTC)

    for i, msg_id in enumerate(msg_ids):
        msg = make_text_message(
            DomainMessageRole.USER, f"Message {i}", message_id=msg_id, session_id=session_id, user_id=user_id
        )
        msg.created_at = base_time + timedelta(seconds=i)
        await message_repo.add_session_message(session_id, msg)

    # Test limit
    limited_messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=3,
        order="asc",
    )
    assert len(limited_messages) == 3
    assert [m.id for m in limited_messages] == msg_ids[:3]

    # Test offset
    offset_messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=2,
        limit=None,
        order="asc",
    )
    assert len(offset_messages) == 3
    assert [m.id for m in offset_messages] == msg_ids[2:]

    # Test offset + limit
    paginated_messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=1,
        limit=2,
        order="asc",
    )
    assert len(paginated_messages) == 2
    assert [m.id for m in paginated_messages] == msg_ids[1:3]


@pytest.mark.asyncio
async def test_list_session_messages_with_branches(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages returns all messages including branches."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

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
    msg1.created_at = base_time

    msg2 = make_text_message(
        DomainMessageRole.ASSISTANT, "Hi there!", message_id=msg2_id, session_id=session_id, user_id=user_id
    )
    msg2.created_at = base_time + timedelta(seconds=1)
    msg2.parent_chat_message_id = msg1_id

    msg3 = make_text_message(
        DomainMessageRole.USER, "How are you?", message_id=msg3_id, session_id=session_id, user_id=user_id
    )
    msg3.created_at = base_time + timedelta(seconds=2)
    msg3.parent_chat_message_id = msg2_id

    msg4 = make_text_message(
        DomainMessageRole.ASSISTANT, "Alternative response", message_id=msg4_id, session_id=session_id, user_id=user_id
    )
    msg4.created_at = base_time + timedelta(seconds=3)
    msg4.parent_chat_message_id = msg1_id

    await message_repo.add_session_message(session_id, msg1)
    await message_repo.add_session_message(session_id, msg2)
    await message_repo.add_session_message(session_id, msg3)
    await message_repo.add_session_message(session_id, msg4)

    # List all messages
    messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=None,
        order="asc",
    )

    # Should return all 4 messages including branch
    assert len(messages) == 4
    message_ids = [m.id for m in messages]
    assert msg1_id in message_ids
    assert msg2_id in message_ids
    assert msg3_id in message_ids
    assert msg4_id in message_ids


@pytest.mark.asyncio
async def test_list_session_messages_preserves_generation_fields(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages preserves generation_request/result fields."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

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

    msg_id = uuid.uuid4()
    msg = make_text_message(
        DomainMessageRole.ASSISTANT, "Test message", message_id=msg_id, session_id=session_id, user_id=user_id
    )
    msg.created_at = datetime.now(UTC)
    msg.generation_request = GenerationRequestSnapshot(model="gpt-4")
    msg.generation_result = GenerationResult(
        token_usage=TokenUsage(total_tokens=100, completion_tokens=50, prompt_tokens=50)
    )

    await message_repo.add_session_message(session_id, msg)

    messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=None,
        order="asc",
    )

    assert len(messages) == 1
    assert messages[0].generation_request is not None
    assert messages[0].generation_request.model == "gpt-4"
    assert messages[0].generation_result is not None
    assert messages[0].generation_result.token_usage is not None
    assert messages[0].generation_result.token_usage.total_tokens == 100
    assert messages[0].generation_result.token_usage.completion_tokens == 50
    assert messages[0].generation_result.token_usage.prompt_tokens == 50


@pytest.mark.asyncio
async def test_list_session_messages_empty_session(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages returns empty list for session with no messages."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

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

    # List messages from empty session
    messages = await message_repo.list_session_messages(
        session_id=session_id,
        offset=0,
        limit=None,
        order="asc",
    )

    assert len(messages) == 0


@pytest.mark.asyncio
async def test_list_session_messages_multiple_sessions(db_session: AsyncSession, db_user: User) -> None:
    """Test that list_session_messages only returns messages from specified session."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)

    user_id = db_user.id
    assert user_id is not None
    session1_id = uuid.uuid4()
    session2_id = uuid.uuid4()

    # Create two sessions
    for session_id in [session1_id, session2_id]:
        domain_session = DomainChatSession(
            id=session_id,
            user_id=user_id,
            title=f"Session {session_id}",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
        await session_repo.create_session(domain_session)

    # Add messages to each session
    base_time = datetime.now(UTC)

    msg1 = make_text_message(DomainMessageRole.USER, "Message in session 1", session_id=session1_id, user_id=user_id)
    msg1.created_at = base_time

    msg2 = make_text_message(DomainMessageRole.USER, "Message in session 2", session_id=session2_id, user_id=user_id)
    msg2.created_at = base_time + timedelta(seconds=1)

    await message_repo.add_session_message(session1_id, msg1)
    await message_repo.add_session_message(session2_id, msg2)

    # List messages from session1
    session1_messages = await message_repo.list_session_messages(
        session_id=session1_id,
        offset=0,
        limit=None,
        order="asc",
    )

    assert len(session1_messages) == 1
    assert session1_messages[0].text_content == "Message in session 1"

    # List messages from session2
    session2_messages = await message_repo.list_session_messages(
        session_id=session2_id,
        offset=0,
        limit=None,
        order="asc",
    )

    assert len(session2_messages) == 1
    assert session2_messages[0].text_content == "Message in session 2"
