"""Bulk message delete regressions: statement count independence and session-scoped fail-closed deletion."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import ChatMessage, ChatSession, User
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl

# Fixed expectations, independent of the implementation: the number of statements the repository may
# issue is the same for a graph with one descendant and a graph with many.
SMALL_DESCENDANT_COUNT = 1
LARGE_DESCENDANT_COUNT = 12


async def _make_session(db: AsyncSession, name: str) -> tuple[uuid.UUID, uuid.UUID]:
    user = User(id=uuid.uuid4(), username=name, email=f"{name}@example.com", role=UserRole.USER, is_active=True)
    db.add(user)
    await db.flush()
    assert user.id is not None
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    db.add(ChatSession(id=session_id, user_id=user.id, title=name, created_at=now, last_activity=now))
    await db.flush()
    return user.id, session_id


def _msg(session_id: uuid.UUID, user_id: uuid.UUID, parent: uuid.UUID | None, msg_id: uuid.UUID | None = None) -> Any:
    return ChatMessage(
        id=msg_id or uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[{"type": "text", "text": "t"}],
        text_content="t",
        parent_chat_message_id=parent,
        created_at=datetime.now(UTC),
    )


async def _add_chain(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID, length: int) -> list[uuid.UUID]:
    """Return ids of a root followed by `length` chained descendants."""
    ids: list[uuid.UUID] = []
    parent: uuid.UUID | None = None
    for _ in range(length + 1):
        message = _msg(session_id, user_id, parent)
        db.add(message)
        await db.flush()
        parent = message.id
        ids.append(message.id)
    return ids


async def _statements_for_removal(db: AsyncSession, descendant_count: int, name: str) -> int:
    user_id, session_id = await _make_session(db, name)
    ids = await _add_chain(db, session_id, user_id, descendant_count)
    statements: list[str] = []

    def _record(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        statements.append(statement)

    bind = db.sync_session.get_bind()
    event.listen(bind, "before_cursor_execute", _record)
    try:
        graph = await ChatMessageRepositoryImpl(db).remove_session_messages(session_id, (ids[0],))
    finally:
        event.remove(bind, "before_cursor_execute", _record)
    assert len(graph.descendant_message_ids) == descendant_count
    remaining = (await db.execute(select(ChatMessage.id).where(ChatMessage.session_id == session_id))).scalars().all()
    assert remaining == []
    return len(statements)


@pytest.mark.asyncio
async def test_remove_session_messages_statement_count_does_not_depend_on_descendant_count(
    db_session: AsyncSession,
) -> None:
    small = await _statements_for_removal(db_session, SMALL_DESCENDANT_COUNT, "bulk-del-small")
    large = await _statements_for_removal(db_session, LARGE_DESCENDANT_COUNT, "bulk-del-large")
    assert small == large


@pytest.mark.asyncio
async def test_remove_session_message_statement_count_does_not_depend_on_descendant_count(
    db_session: AsyncSession,
) -> None:
    counts: list[int] = []
    for descendants, name in ((SMALL_DESCENDANT_COUNT, "single-small"), (LARGE_DESCENDANT_COUNT, "single-large")):
        user_id, session_id = await _make_session(db_session, name)
        ids = await _add_chain(db_session, session_id, user_id, descendants)
        statements: list[str] = []

        def _record(_conn: Any, _cursor: Any, statement: str, *_args: Any, _sink: list[str] = statements) -> None:
            _sink.append(statement)

        bind = db_session.sync_session.get_bind()
        event.listen(bind, "before_cursor_execute", _record)
        try:
            assert await ChatMessageRepositoryImpl(db_session).remove_session_message(session_id, ids[0]) is True
        finally:
            event.remove(bind, "before_cursor_execute", _record)
        counts.append(len(statements))
    assert counts[0] == counts[1]


@pytest.mark.asyncio
async def test_bulk_delete_keeps_other_session_rows_and_sets_null_on_surviving_children(
    db_session: AsyncSession,
) -> None:
    user_id, session_id = await _make_session(db_session, "bulk-del-scope")
    other_user_id, other_session_id = await _make_session(db_session, "bulk-del-scope-other")
    root = _msg(session_id, user_id, None)
    child = _msg(session_id, user_id, root.id)
    # Cross-session child that points at this session's root: it must survive and get parent SET NULL.
    foreign_child = _msg(other_session_id, other_user_id, root.id)
    db_session.add_all([root, child, foreign_child])
    await db_session.flush()
    loaded_child = child  # stays in the identity map across the bulk statement

    graph = await ChatMessageRepositoryImpl(db_session).remove_session_messages(session_id, (root.id,))

    assert graph.descendant_message_ids == (child.id,)
    assert (await db_session.execute(select(ChatMessage.id).where(ChatMessage.session_id == session_id))).all() == []
    survivor = (await db_session.execute(select(ChatMessage).where(ChatMessage.id == foreign_child.id))).scalar_one()
    await db_session.refresh(survivor)
    assert survivor.parent_chat_message_id is None
    assert await db_session.get(ChatMessage, loaded_child.id) is None


@pytest.mark.asyncio
async def test_bulk_delete_never_removes_requested_id_from_another_session(db_session: AsyncSession) -> None:
    user_id, session_id = await _make_session(db_session, "bulk-del-fail-closed")
    other_user_id, other_session_id = await _make_session(db_session, "bulk-del-fail-closed-other")
    mine = _msg(session_id, user_id, None)
    theirs = _msg(other_session_id, other_user_id, None)
    db_session.add_all([mine, theirs])
    await db_session.flush()

    with pytest.raises(AppException) as exc_info:
        await ChatMessageRepositoryImpl(db_session).remove_session_messages(session_id, (mine.id, theirs.id))

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_DELETE_FAILED
    assert (
        await db_session.execute(select(ChatMessage.id).where(ChatMessage.id == theirs.id))
    ).scalar_one() == theirs.id
