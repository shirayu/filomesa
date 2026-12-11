"""Regression tests for chat session revision predicates."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_session, create_test_user


@pytest.mark.asyncio
async def test_update_session_for_user_rejects_stale_revision(db_session: AsyncSession) -> None:
    """A stale metadata update must not change session fields."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    session = await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Original",
            created_at=now,
            last_activity=now,
        )
    )
    bumped = await session_repo.bump_session_revision_for_user(user_id, session_id, expected_revision=1)
    assert bumped is not None

    stale_update = session.model_copy(update={"title": "Stale overwrite", "revision": 1})
    result = await session_repo.update_session_for_user(stale_update, user_id, expected_revision=1)

    current = await session_repo.get_session_by_id_for_user(user_id, session_id)
    assert result is None
    assert current is not None
    assert current.title == "Original"
    assert current.revision == 2


@pytest.mark.asyncio
async def test_update_session_for_user_persists_metadata(db_session: AsyncSession) -> None:
    """A session update carrying metadata must persist that metadata, not just title/activity."""
    from filomesa.domain.value_objects.chat_session import ChatSessionMetadata

    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    session = await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Original",
            created_at=now,
            last_activity=now,
        )
    )

    update = session.model_copy(
        update={
            "title": "Retitled with metadata",
            "metadata": ChatSessionMetadata(message_count=3, models_used=["gpt-4"]),
        }
    )
    result = await session_repo.update_session_for_user(update, user_id, expected_revision=1)

    assert result is not None
    assert result.metadata is not None
    assert result.metadata.message_count == 3
    assert result.metadata.models_used == ["gpt-4"]

    current = await session_repo.get_session_by_id_for_user(user_id, session_id)
    assert current is not None
    assert current.metadata is not None
    assert current.metadata.message_count == 3
    assert current.metadata.models_used == ["gpt-4"]


@pytest.mark.asyncio
async def test_update_session_for_user_accepts_null_metadata(db_session: AsyncSession) -> None:
    """A session update with no metadata must clear the persisted metadata, not fail."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    session = await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Original",
            created_at=now,
            last_activity=now,
        )
    )

    update = session.model_copy(update={"title": "Retitled without metadata", "metadata": None})
    result = await session_repo.update_session_for_user(update, user_id, expected_revision=1)

    assert result is not None
    assert result.title == "Retitled without metadata"
    assert result.metadata is None

    current = await session_repo.get_session_by_id_for_user(user_id, session_id)
    assert current is not None
    assert current.title == "Retitled without metadata"
    assert current.metadata is None


@pytest.mark.asyncio
async def test_bump_session_revision_for_user_rejects_stale_revision(db_session: AsyncSession) -> None:
    """A stale revision bump must not advance the aggregate."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Bump conflict",
            created_at=now,
            last_activity=now,
        )
    )
    first = await session_repo.bump_session_revision_for_user(user_id, session_id, expected_revision=1)
    assert first is not None
    assert first.revision == 2

    second = await session_repo.bump_session_revision_for_user(user_id, session_id, expected_revision=1)

    current = await session_repo.get_session_by_id_for_user(user_id, session_id)
    assert second is None
    assert current is not None
    assert current.revision == 2
