"""Tests for ChatSessionRepositoryImpl.get_session_by_import_source_hash_for_user."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_session, create_test_user


@pytest.mark.asyncio
async def test_get_session_by_import_source_hash_for_user_returns_matching_session(
    db_session: AsyncSession,
) -> None:
    """Lookup should find an owner-scoped session previously imported from the same source."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    import_source_hash = "a" * 64

    session = build_test_session(
        session_id,
        user_id,
        title="Imported session",
        created_at=now,
        last_activity=now,
    )
    session = session.model_copy(update={"import_source_hash": import_source_hash})
    await session_repo.create_session(session)

    found = await session_repo.get_session_by_import_source_hash_for_user(user_id, import_source_hash)

    assert found is not None
    assert found.id == session_id


@pytest.mark.asyncio
async def test_get_session_by_import_source_hash_for_user_returns_none_when_absent(
    db_session: AsyncSession,
) -> None:
    """Lookup should return None when no session with the given import source hash exists for the user."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)

    found = await session_repo.get_session_by_import_source_hash_for_user(user_id, "b" * 64)

    assert found is None


@pytest.mark.asyncio
async def test_get_session_by_import_source_hash_for_user_scopes_to_owner(db_session: AsyncSession) -> None:
    """Lookup must not return a session imported by a different user with the same source hash."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    owner_id = await create_test_user(db_session)
    other_user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    import_source_hash = "c" * 64

    session = build_test_session(
        session_id,
        other_user_id,
        title="Other user's session",
        created_at=now,
        last_activity=now,
    )
    session = session.model_copy(update={"import_source_hash": import_source_hash})
    await session_repo.create_session(session)

    found = await session_repo.get_session_by_import_source_hash_for_user(owner_id, import_source_hash)

    assert found is None
