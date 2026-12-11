"""Contract tests for chat session listing order and preview semantics."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionSort
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
    UnknownPart,
)
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_session, create_test_user


@pytest.mark.asyncio
async def test_list_user_sessions_supports_all_sort_orders(db_session: AsyncSession) -> None:
    """Each exposed session sort uses its documented keys and deterministic ID tie-breaker."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    base_time = datetime(2024, 3, 1, tzinfo=UTC)
    first_id = uuid.UUID("00000000-0000-4000-8000-000000000011")
    second_id = uuid.UUID("00000000-0000-4000-8000-000000000012")
    third_id = uuid.UUID("00000000-0000-4000-8000-000000000013")
    fourth_id = uuid.UUID("00000000-0000-4000-8000-000000000014")

    sessions = (
        (first_id, "Same", base_time, base_time + timedelta(hours=2)),
        (second_id, "same", base_time + timedelta(hours=1), base_time + timedelta(hours=1)),
        (third_id, None, base_time + timedelta(hours=2), base_time + timedelta(hours=3)),
        (fourth_id, "Alpha", base_time + timedelta(hours=3), base_time + timedelta(hours=1)),
    )
    for session_id, title, created_at, last_activity in sessions:
        await session_repo.create_session(
            ChatSession(
                id=session_id,
                user_id=user_id,
                title=title,
                created_at=created_at,
                last_activity=last_activity,
            )
        )

    expected_orders = {
        ChatSessionSort.LAST_ACTIVITY_DESC: [third_id, first_id, second_id, fourth_id],
        ChatSessionSort.LAST_ACTIVITY_ASC: [second_id, fourth_id, first_id, third_id],
        ChatSessionSort.CREATED_AT_DESC: [fourth_id, third_id, second_id, first_id],
        ChatSessionSort.CREATED_AT_ASC: [first_id, second_id, third_id, fourth_id],
        ChatSessionSort.TITLE_ASC: [third_id, fourth_id, first_id, second_id],
        ChatSessionSort.TITLE_DESC: [first_id, second_id, fourth_id, third_id],
    }

    for sort, expected_order in expected_orders.items():
        listed = await session_repo.list_user_sessions(user_id, offset=0, limit=10, sort=sort)
        assert [session.id for session in listed] == expected_order


@pytest.mark.asyncio
async def test_list_user_sessions_preview_has_boundary_and_empty_contract(db_session: AsyncSession) -> None:
    """History previews are capped at 160 codepoints and ignore non-display parts."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    base_time = datetime(2024, 3, 1, tzinfo=UTC)
    long_id = uuid.UUID("00000000-0000-4000-8000-000000000021")
    empty_id = uuid.UUID("00000000-0000-4000-8000-000000000022")

    await session_repo.create_session(
        build_test_session(long_id, user_id, title="Long", created_at=base_time, last_activity=base_time)
    )
    await session_repo.create_session(
        build_test_session(empty_id, user_id, title="Empty", created_at=base_time, last_activity=base_time)
    )
    await message_repo.add_session_message(
        long_id,
        ChatMessage(
            id=uuid.uuid4(),
            role=DomainMessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="x" * 161)],
            session_id=long_id,
            user_id=user_id,
            created_at=base_time,
        ),
    )
    await message_repo.add_session_message(
        empty_id,
        ChatMessage(
            id=uuid.uuid4(),
            role=DomainMessageRole.ASSISTANT,
            parts=[
                TextAttachmentPart(
                    type=ContentPartType.TEXT_ATTACHMENT,
                    filename="hidden.txt",
                    text="not a display preview",
                ),
                ReasoningPart(type=ContentPartType.REASONING, thinking="internal reasoning"),
                UnknownPart(type="future_part"),
            ],
            session_id=empty_id,
            user_id=user_id,
            created_at=base_time,
        ),
    )

    listed = await session_repo.list_user_sessions(user_id, offset=0, limit=10, sort=ChatSessionSort.CREATED_AT_ASC)
    by_id = {session.id: session for session in listed}
    assert by_id[long_id].preview == "x" * 160
    assert by_id[empty_id].preview is None
