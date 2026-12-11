"""Integration tests for ChatSessionRepositoryImpl via UnitOfWork."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.message_factory import make_text_message


@pytest_asyncio.fixture
async def pg_uow(integration_database_url: str) -> AsyncIterator[SqlAlchemyUnitOfWork]:
    """Provide a SqlAlchemyUnitOfWork backed by PostgreSQL."""
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    uow = create_runtime_write_uow(session_factory)
    yield uow
    await engine.dispose()


def _build_session(
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    title: str,
    created_at: datetime,
    last_activity: datetime,
) -> DomainChatSession:
    """Create a domain session with baseline metadata."""
    return DomainChatSession(
        id=session_id,
        user_id=user_id,
        title=title,
        created_at=created_at,
        last_activity=last_activity,
        metadata=ChatSessionMetadata(message_count=0, models_used=None),
    )


def _build_message(
    message_id: uuid.UUID,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    role: DomainMessageRole,
    content: str,
    created_at: datetime,
    model: str | None = None,
    total_tokens: int | None = None,
) -> DomainChatMessage:
    """Create a domain message helper for tests."""
    msg = make_text_message(role, content, message_id=message_id, session_id=session_id, user_id=user_id)
    msg.created_at = created_at
    if model is not None:
        msg.generation_request = GenerationRequestSnapshot(model=model)
    if total_tokens is not None:
        msg.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=total_tokens))
    return msg


@pytest.mark.asyncio
async def test_get_session_by_id_for_user_requires_owner(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Owner-scoped session lookup must not return another user's session."""
    now = datetime.now(UTC)
    async with pg_uow:
        owner = await pg_uow.user.create_user(
            username=f"owner_{uuid.uuid4().hex[:8]}",
            email=f"owner_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        other = await pg_uow.user.create_user(
            username=f"other_{uuid.uuid4().hex[:8]}",
            email=f"other_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        await pg_uow.commit()
    assert owner.id is not None
    assert other.id is not None

    session_id = uuid.uuid4()
    async with pg_uow:
        await pg_uow.chat_session_command.create_session(
            _build_session(
                session_id,
                owner.id,
                title="Owned session",
                created_at=now,
                last_activity=now,
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        assert await pg_uow.chat_session_query.get_session_by_id_for_user(owner.id, session_id) is not None
        assert await pg_uow.chat_session_query.get_session_by_id_for_user(other.id, session_id) is None


@pytest.mark.asyncio
async def test_chat_session_repository_crud_and_metadata_via_uow(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """Verify CRUD, metadata aggregation, and token usage via UnitOfWork."""
    primary_session_id = uuid.uuid4()
    empty_session_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        created = await pg_uow.user.create_user(
            username=f"user_{uuid.uuid4().hex[:8]}",
            email=f"user_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        await pg_uow.commit()
    assert created.id is not None
    user_id = created.id

    primary_session = _build_session(
        primary_session_id,
        user_id,
        title="Primary session",
        created_at=now - timedelta(hours=2),
        last_activity=now - timedelta(hours=1),
    )
    empty_session = _build_session(
        empty_session_id,
        user_id,
        title="Empty session",
        created_at=now - timedelta(minutes=30),
        last_activity=now - timedelta(minutes=15),
    )

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(primary_session)
        await pg_uow.chat_session_command.create_session(empty_session)

        await pg_uow.chat_message_command.add_session_message(
            primary_session_id,
            _build_message(
                uuid.uuid4(),
                primary_session_id,
                user_id,
                role=DomainMessageRole.USER,
                content="Prompt",
                created_at=now - timedelta(minutes=50),
                model="gpt-4",
                total_tokens=20,
            ),
        )
        await pg_uow.chat_message_command.add_session_message(
            primary_session_id,
            _build_message(
                uuid.uuid4(),
                primary_session_id,
                user_id,
                role=DomainMessageRole.ASSISTANT,
                content="Response",
                created_at=now - timedelta(minutes=48),
                model="gpt-3.5-turbo",
                total_tokens=35,
            ),
        )
        await pg_uow.chat_message_command.add_session_message(
            primary_session_id,
            _build_message(
                uuid.uuid4(),
                primary_session_id,
                user_id,
                role=DomainMessageRole.USER,
                content="Follow-up",
                created_at=now - timedelta(minutes=45),
                model="gpt-4",
            ),
        )
        await pg_uow.commit()

    async with pg_uow:
        sessions = await pg_uow.chat_session_list_query.list_user_sessions(user_id, offset=0, limit=10)
        assert len(sessions) == 2

        session_map = {session.id: session for session in sessions}

        enriched_primary = session_map[primary_session_id]
        assert enriched_primary.metadata is not None
        assert enriched_primary.metadata.message_count == 3
        assert enriched_primary.metadata.models_used == ["gpt-4", "gpt-3.5-turbo"]

        enriched_empty = session_map[empty_session_id]
        assert enriched_empty.metadata is not None
        assert enriched_empty.metadata.message_count == 0
        assert enriched_empty.metadata.models_used is None

        updated_session = primary_session.model_copy(
            update={
                "title": "Renamed session",
                "last_activity": now,
                "metadata": ChatSessionMetadata(message_count=99, models_used=["curated-model"]),
            }
        )
        updated = await pg_uow.chat_session_command.update_session(updated_session)
        assert updated.title == "Renamed session"
        await pg_uow.commit()

    async with pg_uow:
        reloaded = await pg_uow.chat_session_query.get_session_by_id(primary_session_id)
        assert reloaded is not None
        assert reloaded.title == "Renamed session"
        assert reloaded.metadata is not None
        assert reloaded.metadata.message_count == 99
        assert reloaded.metadata.models_used == ["curated-model"]

        deleted = await pg_uow.chat_session_command.delete_session(primary_session_id)
        assert deleted is True
        await pg_uow.commit()

    async with pg_uow:
        assert await pg_uow.chat_session_query.get_session_by_id(primary_session_id) is None
        assert await pg_uow.chat_message_query.list_session_messages(primary_session_id, 0, None, "asc") == []
        # Other sessions remain untouched
        assert await pg_uow.chat_session_query.get_session_by_id(empty_session_id) is not None


@pytest.mark.asyncio
async def test_list_user_sessions_orders_and_paginates_via_uow(pg_uow: SqlAlchemyUnitOfWork) -> None:
    """list_user_sessions should honor ordering, pagination, and metadata enrichment."""
    now = datetime.now(UTC)
    async with pg_uow:
        created = await pg_uow.user.create_user(
            username=f"user_{uuid.uuid4().hex[:8]}",
            email=f"user_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        await pg_uow.commit()
    assert created.id is not None
    user_id = created.id
    newest_id = uuid.uuid4()
    middle_id = uuid.uuid4()
    oldest_id = uuid.uuid4()

    newest = _build_session(
        newest_id,
        user_id,
        title="Newest",
        created_at=now - timedelta(minutes=20),
        last_activity=now - timedelta(minutes=5),
    )
    middle = _build_session(
        middle_id,
        user_id,
        title="Middle",
        created_at=now - timedelta(hours=1),
        last_activity=now - timedelta(minutes=30),
    )
    oldest = _build_session(
        oldest_id,
        user_id,
        title="Oldest",
        created_at=now - timedelta(hours=3),
        last_activity=now - timedelta(hours=2, minutes=45),
    )

    async with pg_uow:
        await pg_uow.chat_session_command.create_session(newest)
        await pg_uow.chat_session_command.create_session(middle)
        await pg_uow.chat_session_command.create_session(oldest)

        await pg_uow.chat_message_command.add_session_message(
            newest_id,
            _build_message(
                uuid.uuid4(),
                newest_id,
                user_id,
                role=DomainMessageRole.USER,
                content="Recent prompt",
                created_at=now - timedelta(minutes=6),
                model="gpt-4o-mini",
                total_tokens=11,
            ),
        )
        await pg_uow.chat_message_command.add_session_message(
            newest_id,
            _build_message(
                uuid.uuid4(),
                newest_id,
                user_id,
                role=DomainMessageRole.ASSISTANT,
                content="Recent reply",
                created_at=now - timedelta(minutes=5, seconds=30),
                model="gpt-4o-mini",
                total_tokens=7,
            ),
        )
        await pg_uow.chat_message_command.add_session_message(
            middle_id,
            _build_message(
                uuid.uuid4(),
                middle_id,
                user_id,
                role=DomainMessageRole.USER,
                content="Older prompt",
                created_at=now - timedelta(minutes=40),
                model="gpt-3.5-turbo",
                total_tokens=3,
            ),
        )
        await pg_uow.commit()

    async with pg_uow:
        repo = pg_uow.chat_session_query
        assert isinstance(repo, ChatSessionRepositoryImpl)
        first_page = await repo.list_user_sessions(user_id, offset=0, limit=2)
        assert [session.id for session in first_page] == [newest_id, middle_id]

        newest_session = first_page[0]
        assert newest_session.metadata is not None
        assert newest_session.metadata.message_count == 2
        assert newest_session.metadata.models_used == ["gpt-4o-mini"]

        middle_session = first_page[1]
        assert middle_session.metadata is not None
        assert middle_session.metadata.message_count == 1
        assert middle_session.metadata.models_used == ["gpt-3.5-turbo"]

        second_page = await repo.list_user_sessions(user_id, offset=2, limit=2)
        assert [session.id for session in second_page] == [oldest_id]
        oldest_session = second_page[0]
        assert oldest_session.metadata is not None
        assert oldest_session.metadata.message_count == 0
        assert oldest_session.metadata.models_used is None
