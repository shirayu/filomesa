"""Tests for ChatMessageRepositoryImpl delete operations and their session scoping."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.asyncio
async def test_remove_session_message_nonexistent_session(db_session: AsyncSession) -> None:
    """Test remove_session_message returns False when session doesn't exist."""
    message_repo = ChatMessageRepositoryImpl(db_session)
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()

    result = await message_repo.remove_session_message(session_id, message_id)
    assert result is False


@pytest.mark.asyncio
async def test_remove_session_message_wrong_session(db_session: AsyncSession) -> None:
    """Test remove_session_message returns False when message belongs to different session."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id_1 = uuid.uuid4()
    session_id_2 = uuid.uuid4()
    now = datetime.now(UTC)

    # Create two sessions
    await session_repo.create_session(
        build_test_session(session_id_1, user_id, title="Session 1", created_at=now, last_activity=now)
    )
    await session_repo.create_session(
        build_test_session(session_id_2, user_id, title="Session 2", created_at=now, last_activity=now)
    )

    # Add message to session_id_1
    message_id = uuid.uuid4()
    await message_repo.add_session_message(
        session_id_1,
        build_test_message(
            message_id, session_id_1, user_id, role=DomainMessageRole.USER, content="Test", created_at=now
        ),
    )

    # Try to delete it from session_id_2 - should fail
    result = await message_repo.remove_session_message(session_id_2, message_id)
    assert result is False


@pytest.mark.asyncio
async def test_remove_session_message_invalid_uuid(db_session: AsyncSession) -> None:
    """Test remove_session_message with invalid UUID returns False."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Test", created_at=now, last_activity=now)
    )

    result = await message_repo.remove_session_message(session_id, "invalid-uuid")  # pyright: ignore[reportArgumentType]  # Testing invalid UUID handling
    assert result is False


@pytest.mark.asyncio
async def test_delete_messages_in_session_invalid_uuid(db_session: AsyncSession) -> None:
    """Test _delete_messages_in_session with invalid UUID returns False."""
    message_repo = ChatMessageRepositoryImpl(db_session)

    result = await message_repo._delete_messages_in_session(
        uuid.uuid4(),
        ("invalid-uuid",),  # pyright: ignore[reportArgumentType]  # Testing invalid UUID handling
    )
    assert result is False


@pytest.mark.asyncio
async def test_delete_messages_in_session_nonexistent(db_session: AsyncSession) -> None:
    """Test _delete_messages_in_session returns False when message doesn't exist."""
    message_repo = ChatMessageRepositoryImpl(db_session)

    result = await message_repo._delete_messages_in_session(uuid.uuid4(), (uuid.uuid4(),))
    assert result is False


@pytest.mark.asyncio
async def test_delete_messages_in_session_wrong_session_fails_closed(db_session: AsyncSession) -> None:
    """Test _delete_messages_in_session returns False for a row that belongs to another session."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)

    owning_session_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    now = datetime.now(UTC)
    await session_repo.create_session(
        build_test_session(owning_session_id, user_id, title="Owner", created_at=now, last_activity=now)
    )
    await session_repo.create_session(
        build_test_session(other_session_id, user_id, title="Other", created_at=now, last_activity=now)
    )

    message_id = uuid.uuid4()
    message = build_test_message(
        message_id,
        owning_session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="hello",
        created_at=now,
    )
    saved = await message_repo.add_session_message(owning_session_id, message)
    assert saved.id is not None

    result = await message_repo._delete_messages_in_session(other_session_id, (saved.id,))
    assert result is False

    still_present = await message_repo.get_message_in_session(owning_session_id, saved.id)
    assert still_present is not None
