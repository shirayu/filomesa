"""Tests for chat session value object behavior."""

import uuid
from datetime import UTC, datetime

from filomesa.domain.value_objects.chat_session import ChatSession


def test_with_next_revision_returns_copy_without_mutating_original() -> None:
    """Revision increments are immutable aggregate state transitions."""
    session = ChatSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        revision=4,
    )

    next_session = session.with_next_revision()

    assert next_session.id == session.id
    assert next_session.user_id == session.user_id
    assert next_session.revision == 5
    assert session.revision == 4


def test_belongs_to_user_matches_only_the_owner() -> None:
    """Ownership is decided by the session's user id, not by any other user."""
    owner_id = uuid.uuid4()
    session = ChatSession.create(session_id=uuid.uuid4(), user_id=owner_id)

    assert session.belongs_to_user(owner_id) is True
    assert session.belongs_to_user(uuid.uuid4()) is False
