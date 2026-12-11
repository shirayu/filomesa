"""Integration tests for owner-scoped chat message repository lookups."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.asyncio
async def test_get_message_in_session_requires_session_match(db_session: AsyncSession) -> None:
    """Session-scoped message lookup must not return a message from another session."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    message_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    await session_repo.create_session(
        build_test_session(other_session_id, user_id, title="Other", created_at=now, last_activity=now)
    )
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            message_id,
            session_id,
            user_id,
            role=DomainMessageRole.USER,
            content="Scoped message",
            created_at=now,
        ),
    )

    assert await message_repo.get_message_in_session(session_id, message_id) is not None
    assert await message_repo.get_message_in_session(other_session_id, message_id) is None


@pytest.mark.asyncio
async def test_get_message_in_session_returns_none_for_invalid_message_id(db_session: AsyncSession) -> None:
    """Session-scoped message lookup treats invalid message IDs as not found."""
    message_repo = ChatMessageRepositoryImpl(db_session)

    result = await message_repo.get_message_in_session(
        uuid.uuid4(),
        "invalid-uuid",  # pyright: ignore[reportArgumentType]  # intentional invalid boundary value
    )

    assert result is None
