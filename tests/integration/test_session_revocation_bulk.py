"""Bulk revocation regressions for refresh and auth session repositories."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.infrastructure.database.models import AuthSession, RefreshSession, User, UserRole
from filomesa.infrastructure.database.repositories.auth_session import AuthSessionRepository
from filomesa.infrastructure.database.repositories.refresh_session import RefreshSessionRepository

NOW = datetime(2030, 1, 1, tzinfo=UTC)
REVOKED_EARLIER = datetime(2029, 12, 1, tzinfo=UTC)
# Fixed expectation: one UPDATE regardless of how many rows match.
EXPECTED_REVOKE_STATEMENTS = 1


def _row(model: Any, user_id: uuid.UUID, family_id: uuid.UUID, revoked_at: datetime | None) -> Any:
    return model(
        id=uuid.uuid4(),
        user_id=user_id,
        # Unique per row: fixed hashes collide with rows other tests leave behind in the shared database.
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        token_family_id=family_id,
        expires_at=NOW + timedelta(days=30),
        revoked_at=revoked_at,
    )


CASES = [
    pytest.param((RefreshSession, RefreshSessionRepository), id="refresh_session"),
    pytest.param((AuthSession, AuthSessionRepository), id="auth_session"),
]


async def _make_user(db: AsyncSession, name: str) -> uuid.UUID:
    user = User(id=uuid.uuid4(), username=name, email=f"{name}@example.com", role=UserRole.USER, is_active=True)
    db.add(user)
    await db.flush()
    assert user.id is not None
    return user.id


def _count_statements(db: AsyncSession) -> list[str]:
    statements: list[str] = []

    def _record(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        statements.append(statement)

    event.listen(db.sync_session.get_bind(), "before_cursor_execute", _record)
    return statements


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES)
async def test_revoke_family_counts_only_active_rows_and_keeps_loaded_rows_consistent(
    case: tuple[Any, Callable[[AsyncSession], Any]], db_session: AsyncSession
) -> None:
    user_id = await _make_user(db_session, f"bulk-family-{case[0].__name__}")
    family = uuid.uuid4()
    active_a = _row(case[0], user_id, family, None)
    active_b = _row(case[0], user_id, family, None)
    already = _row(case[0], user_id, family, REVOKED_EARLIER)
    other_family = _row(case[0], user_id, uuid.uuid4(), None)
    db_session.add_all([active_a, active_b, already, other_family])
    await db_session.flush()

    repo = case[1](db_session)
    assert await repo.revoke_family(family, NOW) == 2

    # Rows already loaded in this AsyncSession must not go stale (identity map).
    assert active_a.revoked_at == NOW
    assert active_b.revoked_at == NOW
    reread = (await db_session.execute(select(case[0]).where(case[0].id == active_a.id))).scalar_one()
    assert reread.revoked_at == NOW
    assert already.revoked_at == REVOKED_EARLIER
    assert other_family.revoked_at is None
    assert await repo.revoke_family(family, NOW + timedelta(seconds=1)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES)
async def test_revoke_all_for_user_counts_only_active_rows_of_that_user(
    case: tuple[Any, Callable[[AsyncSession], Any]], db_session: AsyncSession
) -> None:
    user_id = await _make_user(db_session, f"bulk-user-{case[0].__name__}")
    other_id = await _make_user(db_session, f"bulk-other-{case[0].__name__}")
    mine_active = _row(case[0], user_id, uuid.uuid4(), None)
    mine_revoked = _row(case[0], user_id, uuid.uuid4(), REVOKED_EARLIER)
    theirs = _row(case[0], other_id, uuid.uuid4(), None)
    db_session.add_all([mine_active, mine_revoked, theirs])
    await db_session.flush()

    repo = case[1](db_session)
    assert await repo.revoke_all_for_user(user_id, NOW) == 1

    assert mine_active.revoked_at == NOW
    assert mine_revoked.revoked_at == REVOKED_EARLIER
    assert theirs.revoked_at is None
    assert await repo.revoke_all_for_user(user_id, NOW + timedelta(seconds=1)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("method", ["revoke_family", "revoke_all_for_user"])
async def test_revoke_statement_count_does_not_depend_on_row_count(
    case: tuple[Any, Callable[[AsyncSession], Any]], method: str, db_session: AsyncSession
) -> None:
    user_id = await _make_user(db_session, f"bulk-count-{case[0].__name__}-{method}"[:40])
    family = uuid.uuid4()
    db_session.add_all([_row(case[0], user_id, family, None) for _ in range(5)])
    await db_session.flush()

    repo = case[1](db_session)
    call: Callable[[Any, datetime], Awaitable[int]] = getattr(repo, method)
    key = family if method == "revoke_family" else user_id

    statements = _count_statements(db_session)
    assert await call(key, NOW) == 5
    assert len(statements) == EXPECTED_REVOKE_STATEMENTS, statements
    assert statements[0].lstrip().upper().startswith("UPDATE")
