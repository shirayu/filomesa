"""Barrier race between a durable action expiry and a concurrent session delete.

Extends the deadline-barrier convention in `test_durable_action_lifecycle_race.py`
with a session-delete race. `expire_action_with_fallback`
(`filomesa/usecase/chat/durable_action_settlement.py`) and
`DeleteChatSessionUseCase.execute()`
(`filomesa/usecase/chat/delete_chat_session.py`) both take a real row lock on
the *same* `chat_sessions` row before committing:

* Expiry locks the session row via `lock_session_by_id`
  (`filomesa/infrastructure/database/repositories/durable_action_admission.py`)
  before its conditional `durable_chat_actions` UPDATE, and fails closed
  (`finish_durable_action_after_session_lock` returns `False`) if the session
  row is gone by the time it acquires the lock.
* Delete claims the session row with an atomic
  `UPDATE chat_sessions ... WHERE revision = expected_revision`
  (`claim_session_delete_for_user` in
  `filomesa/infrastructure/database/repositories/chat_session_helpers.py`),
  which serializes against expiry's `SELECT ... FOR UPDATE` on the same row.

Whichever transaction commits first wins deterministically; the loser observes
a genuine DB-level conflict (an `AppException` from expiry, or `success=False`
from delete), and there is no partial/orphaned state afterward.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.usecase.chat.delete_chat_session import (
    DeleteChatSessionUseCase,
    DeleteChatSessionUseCaseRequest,
)
from filomesa.usecase.chat.durable_action_settlement import expire_action_with_fallback
from tests.factories import (
    make_session_revision,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.stop_stream_race_utils import prepare_claimed_send_action

_COUNT_STATEMENT_BY_TABLE = {
    "durable_chat_actions": text("SELECT count(*) FROM durable_chat_actions WHERE session_id = :session_id"),
    "chat_session_settlements": text("SELECT count(*) FROM chat_session_settlements WHERE session_id = :session_id"),
}


async def _count_rows(sessions: async_sessionmaker[Any], table: str, session_id: uuid.UUID) -> int:
    uow = create_runtime_write_uow(sessions)
    async with uow:
        assert uow._session is not None
        result = await uow._session.execute(_COUNT_STATEMENT_BY_TABLE[table], {"session_id": session_id})
        return int(result.scalar_one())


@pytest.mark.asyncio
async def test_expire_and_session_delete_race_leaves_no_partial_state(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    action, claimed_action, _owner_id, session_id, user_id = await prepare_claimed_send_action(
        sessions, lease_window="50 milliseconds"
    )
    barrier = asyncio.Barrier(2)

    async def expire() -> bool:
        await barrier.wait()
        await asyncio.sleep(0.05)  # lint: allow-real-sleep - stagger expiry in the real DB lease race window
        try:
            await expire_action_with_fallback(
                uow=create_runtime_write_uow(sessions),
                action=claimed_action,
                result={"status": "delete-race-expired"},
            )
        except AppException as error:
            assert error.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
            return False
        return True

    async def delete_session() -> bool:
        uow = create_runtime_write_uow(sessions)
        usecase = DeleteChatSessionUseCase(uow, AsyncMock(spec=MediaStorageInterface))
        await barrier.wait()
        await asyncio.sleep(0.05)  # lint: allow-real-sleep - stagger deletion in the real DB lease race window
        try:
            response = await usecase.execute(
                DeleteChatSessionUseCaseRequest(
                    session_id=session_id,
                    user_id=user_id,
                    expected_revision=make_session_revision(2),
                )
            )
        except AppException:
            return False
        return response.success

    try:
        expired, deleted = await asyncio.gather(expire(), delete_session())

        # Exactly one side must win: the same `chat_sessions` row lock that
        # gates expiry's `lock_session_by_id` also gates delete's atomic
        # revision-conditioned UPDATE, so the two outcomes are mutually
        # exclusive, never both true and never both false.
        assert expired != deleted

        verify_uow = create_runtime_write_uow(sessions)
        async with verify_uow:
            remaining_action = await verify_uow.durable_action.get_action(action.action_id)
            session_row = await verify_uow.chat_session_query.get_session_by_id_for_user(user_id, session_id)

        if deleted:
            # Delete won: the session and its cascaded durable action/settlement
            # rows must all be gone, with no orphaned action left behind.
            assert session_row is None
            assert remaining_action is None
            assert await _count_rows(sessions, "durable_chat_actions", session_id) == 0
            assert await _count_rows(sessions, "chat_session_settlements", session_id) == 0
        else:
            # Expiry won: the session still exists, and the action reached a
            # clean terminal EXPIRED state rather than being left CLAIMED or
            # partially settled.
            assert session_row is not None
            assert remaining_action is not None
            assert remaining_action.terminal_result == {"status": "delete-race-expired"}
    finally:
        await engine.dispose()
