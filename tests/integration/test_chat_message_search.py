"""Tests for ChatMessageRepositoryImpl search functionality."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.asyncio
async def test_search_messages_is_case_insensitive(db_session: AsyncSession) -> None:
    """Ensure search matches regardless of casing and counts consistently."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Test session",
            created_at=now,
            last_activity=now,
        )
    )

    matching_message = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="MixedCase Hello World",
        created_at=now,
    )
    await message_repo.add_session_message(session_id, matching_message)
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            uuid.uuid4(),
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="irrelevant text",
            created_at=now,
        ),
    )

    lower_results = await message_repo.search_session_messages(session_id, ["hello"])
    upper_results = await message_repo.search_session_messages(session_id, ["HELLO"])

    assert [msg.id for msg in lower_results] == [matching_message.id]
    assert [msg.id for msg in upper_results] == [matching_message.id]
    assert await message_repo.count_search_results(session_id, ["HeLlO"]) == 1


@pytest.mark.asyncio
async def test_search_messages_with_offset(db_session: AsyncSession) -> None:
    """Test search_session_messages with offset parameter."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    base_time = datetime(2024, 1, 1, tzinfo=UTC)

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Test", created_at=base_time, last_activity=base_time)
    )

    # Create 3 messages with "test" keyword
    message_ids: list[uuid.UUID] = []
    for i in range(3):
        msg_id = uuid.uuid4()
        message_ids.append(msg_id)
        await message_repo.add_session_message(
            session_id,
            build_test_message(
                msg_id,
                session_id,
                user_id,
                role=DomainMessageRole.USER,
                content=f"test message {i}",
                created_at=base_time.replace(hour=i),
            ),
        )

    # Search with offset=1 should skip the first result (newest)
    results = await message_repo.search_session_messages(session_id, ["test"], offset=1)
    assert len(results) == 2


@pytest.mark.asyncio
async def test_search_messages_with_zero_limit_returns_all_matches(db_session: AsyncSession) -> None:
    """A zero limit should mean no SQL LIMIT clause is applied."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    base_time = datetime(2024, 1, 1, tzinfo=UTC)

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Unlimited", created_at=base_time, last_activity=base_time)
    )

    for i in range(3):
        await message_repo.add_session_message(
            session_id,
            build_test_message(
                uuid.uuid4(),
                session_id,
                user_id,
                role=DomainMessageRole.USER,
                content=f"limit test {i}",
                created_at=base_time.replace(hour=i),
            ),
        )

    results = await message_repo.search_session_messages(session_id, ["limit"], limit=0)

    assert len(results) == 3


@pytest.mark.asyncio
async def test_search_messages_empty_query_raises_error(db_session: AsyncSession) -> None:
    """Test that empty query raises AppException."""
    from filomesa.domain.errors.exceptions import AppException

    message_repo = ChatMessageRepositoryImpl(db_session)
    session_id = uuid.uuid4()

    with pytest.raises(AppException):
        await message_repo.search_session_messages(session_id, [])


@pytest.mark.asyncio
async def test_search_messages_skips_empty_terms(db_session: AsyncSession) -> None:
    """Test that empty or whitespace-only terms are skipped."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Test", created_at=now, last_activity=now)
    )

    msg_id = uuid.uuid4()
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            msg_id, session_id, user_id, role=DomainMessageRole.USER, content="hello world", created_at=now
        ),
    )

    # Query with empty terms should be skipped
    results = await message_repo.search_session_messages(session_id, ["hello", "  ", "", "world"])
    assert len(results) == 1
    assert results[0].id == msg_id


@pytest.mark.asyncio
async def test_search_messages_require_all_terms(db_session: AsyncSession) -> None:
    """Space-separated terms must all exist in the message content."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    base_time = datetime(2024, 1, 1, tzinfo=UTC)

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="AND search",
            created_at=base_time,
            last_activity=base_time,
        )
    )

    matching_message = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="Deep blue ocean",
        created_at=base_time,
    )
    await message_repo.add_session_message(session_id, matching_message)
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            uuid.uuid4(),
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="Deep dive only",
            created_at=base_time.replace(hour=1),
        ),
    )
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            uuid.uuid4(),
            session_id,
            user_id,
            role=DomainMessageRole.USER,
            content="blue ocean only",
            created_at=base_time.replace(hour=2),
        ),
    )

    results = await message_repo.search_session_messages(session_id, ["deep", "ocean"])

    assert [msg.id for msg in results] == [matching_message.id]
    assert await message_repo.count_search_results(session_id, ["deep", "ocean"]) == 1


@pytest.mark.asyncio
async def test_search_messages_matches_session_title(db_session: AsyncSession) -> None:
    """Session title matches should surface messages even without content matches."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    base_time = datetime(2024, 1, 1, tzinfo=UTC)

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Project Orion",
            created_at=base_time,
            last_activity=base_time,
        )
    )

    newest_message = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.ASSISTANT,
        content="No keyword here",
        created_at=base_time.replace(hour=2),
    )
    older_message = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="Still unrelated",
        created_at=base_time.replace(hour=1),
    )
    await message_repo.add_session_message(session_id, older_message)
    await message_repo.add_session_message(session_id, newest_message)

    results = await message_repo.search_session_messages(session_id, ["orion"], target=MessageSearchTarget.TITLE)

    assert [msg.id for msg in results] == [newest_message.id, older_message.id]
    assert await message_repo.count_search_results(session_id, ["orion"], target=MessageSearchTarget.TITLE) == 2

    content_only = await message_repo.search_session_messages(session_id, ["orion"], target=MessageSearchTarget.CONTENT)
    assert content_only == []
