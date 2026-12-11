"""Tests for ChatSessionRepositoryImpl."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_session import ChatSessionSort
from filomesa.domain.value_objects.content_part import ContentPartType, TextAttachmentPart, TextPart
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.asyncio
async def test_list_user_sessions_enriches_metadata(db_session: AsyncSession) -> None:
    """list_user_sessions should aggregate counts and distinct models per session."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    first_session_id = uuid.uuid4()
    second_session_id = uuid.uuid4()

    first_session = build_test_session(
        first_session_id,
        user_id,
        title="Primary",
        created_at=now - timedelta(hours=2),
        last_activity=now - timedelta(hours=1),
    )
    second_session = build_test_session(
        second_session_id,
        user_id,
        title="Secondary",
        created_at=now - timedelta(hours=1),
        last_activity=now,
    )

    await session_repo.create_session(first_session)
    await session_repo.create_session(second_session)

    await message_repo.add_session_message(
        first_session_id,
        build_test_message(
            uuid.uuid4(),
            first_session_id,
            user_id,
            role=DomainMessageRole.USER,
            content="Hello",
            created_at=now - timedelta(minutes=50),
            model="gpt-4",
            total_tokens=15,
        ),
    )
    await message_repo.add_session_message(
        first_session_id,
        build_test_message(
            uuid.uuid4(),
            first_session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="Reply",
            created_at=now - timedelta(minutes=48),
            model="gpt-4",
            total_tokens=25,
        ),
    )
    await message_repo.add_session_message(
        second_session_id,
        build_test_message(
            uuid.uuid4(),
            second_session_id,
            user_id,
            role=DomainMessageRole.USER,
            content="Another request",
            created_at=now - timedelta(minutes=5),
            model="gpt-3.5-turbo",
            total_tokens=5,
        ),
    )

    sessions = await session_repo.list_user_sessions(user_id, offset=0, limit=10)

    assert len(sessions) == 2

    secondary_session = next(session for session in sessions if session.id == second_session_id)
    assert secondary_session.metadata is not None
    assert secondary_session.metadata.message_count == 1
    assert secondary_session.metadata.models_used == ["gpt-3.5-turbo"]

    primary_session = next(session for session in sessions if session.id == first_session_id)
    assert primary_session.metadata is not None
    assert primary_session.metadata.message_count == 2
    # models_used should be distinct even when same model repeated
    assert primary_session.metadata.models_used == ["gpt-4"]


@pytest.mark.asyncio
async def test_list_user_sessions_handles_sessions_without_messages(db_session: AsyncSession) -> None:
    """Sessions without messages should still return zero counts."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Empty session",
            created_at=now,
            last_activity=now,
        )
    )

    sessions = await session_repo.list_user_sessions(user_id, offset=0, limit=5)
    assert len(sessions) == 1
    metadata = sessions[0].metadata
    assert metadata is not None
    assert metadata.message_count == 0
    assert metadata.models_used is None


@pytest.mark.asyncio
async def test_list_user_sessions_filters_sorts_counts_and_builds_preview(db_session: AsyncSession) -> None:
    """History listing applies server-side filters and derives a bounded display preview."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    foreign_user_id = await create_test_user(db_session)
    base_time = datetime(2024, 3, 1, tzinfo=UTC)
    alpha_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    beta_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
    foreign_id = uuid.UUID("00000000-0000-4000-8000-000000000003")

    await session_repo.create_session(
        build_test_session(alpha_id, user_id, title="Alpha topic", created_at=base_time, last_activity=base_time)
    )
    await session_repo.create_session(
        build_test_session(beta_id, user_id, title="Beta topic", created_at=base_time, last_activity=base_time)
    )
    await session_repo.create_session(
        build_test_session(
            foreign_id, foreign_user_id, title="Alpha foreign", created_at=base_time, last_activity=base_time
        )
    )
    await message_repo.add_session_message(
        alpha_id,
        build_test_message(
            uuid.uuid4(),
            alpha_id,
            user_id,
            role=DomainMessageRole.USER,
            content="alpha",
            created_at=base_time,
            model="model-a",
        ),
    )
    await message_repo.add_session_message(
        beta_id,
        build_test_message(
            uuid.uuid4(),
            beta_id,
            user_id,
            role=DomainMessageRole.USER,
            content="beta",
            created_at=base_time,
            model="model-b",
        ),
    )
    visible = ChatMessage(
        id=uuid.uuid4(),
        role=DomainMessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="  visible\npreview\ttext  ")],
        session_id=alpha_id,
        user_id=user_id,
        created_at=base_time.replace(hour=1),
    )
    attachment_only = ChatMessage(
        id=uuid.uuid4(),
        role=DomainMessageRole.ASSISTANT,
        parts=[
            TextAttachmentPart(
                type=ContentPartType.TEXT_ATTACHMENT,
                filename="secret.txt",
                text="must not be shown",
            )
        ],
        session_id=alpha_id,
        user_id=user_id,
        created_at=base_time.replace(hour=2),
    )
    await message_repo.add_session_message(alpha_id, visible)
    await message_repo.add_session_message(alpha_id, attachment_only)

    title_sorted = await session_repo.list_user_sessions(
        user_id, offset=0, limit=1, title_query="topic", sort=ChatSessionSort.TITLE_ASC
    )
    assert [session.id for session in title_sorted] == [alpha_id]
    assert title_sorted[0].preview == "alpha"
    assert await session_repo.count_user_sessions(user_id, title_query="topic") == 2

    model_filtered = await session_repo.list_user_sessions(user_id, offset=0, limit=10, model_id="model-b")
    assert [session.id for session in model_filtered] == [beta_id]


@pytest.mark.asyncio
async def test_list_sessions_older_than_orders_and_limits(db_session: AsyncSession) -> None:
    """list_sessions_older_than should return oldest stale sessions up to the limit."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    oldest_id = uuid.uuid4()
    stale_id = uuid.uuid4()
    fresh_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(
            oldest_id,
            user_id,
            title="Oldest",
            created_at=now - timedelta(days=90),
            last_activity=now - timedelta(days=90),
        )
    )
    await session_repo.create_session(
        build_test_session(
            stale_id,
            user_id,
            title="Stale",
            created_at=now - timedelta(days=60),
            last_activity=now - timedelta(days=60),
        )
    )
    await session_repo.create_session(
        build_test_session(
            fresh_id,
            user_id,
            title="Fresh",
            created_at=now - timedelta(days=1),
            last_activity=now - timedelta(days=1),
        )
    )
    await db_session.commit()

    sessions = await session_repo.list_sessions_older_than(now - timedelta(days=30), limit=1)

    assert [session.id for session in sessions] == [oldest_id]


@pytest.mark.asyncio
async def test_delete_session_for_user_rejects_stale_revision_without_deleting_children(
    db_session: AsyncSession,
) -> None:
    """A stale delete must not remove a session or its message graph."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Delete conflict",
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
            role=DomainMessageRole.USER,
            content="Keep me",
            created_at=now,
        ),
    )
    bumped = await session_repo.bump_session_revision_for_user(user_id, session_id, expected_revision=1)
    assert bumped is not None
    assert bumped.revision == 2

    deleted = await session_repo.delete_session_for_user(user_id, session_id, expected_revision=1)

    assert deleted is False
    assert await session_repo.get_session_by_id_for_user(user_id, session_id) is not None
    assert await message_repo.get_message_in_session(session_id, message_id) is not None


@pytest.mark.asyncio
async def test_delete_session_for_user_deletes_only_after_matching_revision(db_session: AsyncSession) -> None:
    """A matching delete claims the expected revision before deleting the session graph."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Delete winner",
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
            role=DomainMessageRole.USER,
            content="Delete me",
            created_at=now,
        ),
    )

    deleted = await session_repo.delete_session_for_user(user_id, session_id, expected_revision=1)

    assert deleted is True
    assert await session_repo.get_session_by_id_for_user(user_id, session_id) is None
    assert await message_repo.get_message_in_session(session_id, message_id) is None


@pytest.mark.asyncio
async def test_update_session_clears_metadata_when_absent(db_session: AsyncSession) -> None:
    """Update must persist a null session_metadata column when the domain session carries none."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    created = await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Original",
            created_at=now,
            last_activity=now,
        )
    )

    update = created.model_copy(update={"title": "Retitled", "metadata": None})
    updated = await session_repo.update_session(update)

    assert updated.title == "Retitled"
    assert updated.metadata is None

    reloaded = await session_repo.get_session_by_id(session_id)
    assert reloaded is not None
    assert reloaded.title == "Retitled"
    assert reloaded.metadata is None


@pytest.mark.asyncio
async def test_update_session_not_found(db_session: AsyncSession) -> None:
    """Update should raise ValueError when session does not exist."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    non_existent_session_id = uuid.uuid4()
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    session = build_test_session(
        non_existent_session_id,
        user_id,
        title="Non-existent",
        created_at=now,
        last_activity=now,
    )

    with pytest.raises(ValueError, match=f"Session with ID {non_existent_session_id} not found"):
        await session_repo.update_session(session)


@pytest.mark.asyncio
async def test_delete_session_not_found_returns_false(db_session: AsyncSession) -> None:
    """Delete should return False when session does not exist."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    non_existent_session_id = uuid.uuid4()

    result = await session_repo.delete_session(non_existent_session_id)
    assert result is False


@pytest.mark.asyncio
async def test_convert_session_with_none_id_raises_error(db_session: AsyncSession) -> None:
    """_convert_session_to_domain_entity should raise ValueError when session ID is None."""
    from filomesa.infrastructure.database.models import ChatSession as InfraChatSession

    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)

    # Create an infrastructure session with None ID (directly bypassing validation)
    infra_session = InfraChatSession(
        id=None,
        user_id=user_id,
        title="Test",
        created_at=now,
        last_activity=now,
    )

    with pytest.raises(ValueError, match="Session ID cannot be None"):
        session_repo._convert_session_to_domain_entity(infra_session)
