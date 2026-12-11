"""Real-DB proof that Stop convergence is DB-driven, not registry-shared.

`StopPersistedStreamUseCase` persists a stop intent before touching any
process-local `ChatStreamRegistryInterface`, then polls the database for a
terminal or pending outcome (see
`filomesa/usecase/chat/stop_persisted_stream.py`). This module proves that
guarantee holds even when:

* the Stop requester and the stream "owner" do not share the same in-process
  registry instance (cross-instance Stop), and
* the owner's registry entry is simply never resolved because the owning
  process/task disappeared (process loss) -- the DB action is still
  independently expirable/terminalizable by a separate reconciler, and a
  subsequent Stop poll (or direct DB read) observes the terminal state.

Both scenarios use `asyncio.Barrier(2)` to align the Stop poll and the
concurrent DB-side settlement, following the existing convention in
`test_durable_action_lifecycle_race.py`.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import (
    ChatStreamRegistryInterface,
    ChatStreamStopResult,
)
from filomesa.domain.value_objects.durable_action_contract import StopPending, TerminalActionSettlement
from filomesa.domain.value_objects.durable_action_state import NewDurableAction
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.usecase.chat.durable_action_settlement import expire_action_with_fallback
from filomesa.usecase.chat.stop_persisted_stream import (
    StopPersistedStreamUseCase,
    StopPersistedStreamUseCaseRequest,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.stop_stream_race_utils import prepare_claimed_send_action


class _NeverResolvingRegistry(ChatStreamRegistryInterface):
    """A separate-process registry double: it has no entry for this stream.

    This simulates two properties at once:

    * cross-instance: the Stop requester's registry is a distinct instance
      from whatever registry (if any) the stream owner process registered
      the stream on, so there is nothing to find here.
    * process loss: even if the owner had registered, a registry whose
      entry is never resolved (`resolve_stopped`/`resolve_naturally_completed`/
      `release` never called) must not be what Stop convergence depends on.
    """

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("cross-instance requester never registers a stream")

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("cross-instance requester never awaits cancellation")

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        raise AppException(
            ChatErrorCode.STREAM_NOT_FOUND,
            "no local stream registered on this instance",
        )

    def resolve_stopped(
        self, *, session_id: SessionId, assistant_message_id: MessageId, result: ChatStreamStopResult
    ) -> None:
        raise AssertionError("never resolved by this instance")

    def resolve_failed(self, *, session_id: SessionId, assistant_message_id: MessageId, error: BaseException) -> None:
        raise AssertionError("never resolved by this instance")

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("never resolved by this instance")

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("never resolved by this instance")


@pytest.mark.asyncio
async def test_cross_instance_stop_converges_to_pending_without_shared_registry(
    integration_database_url: str,
) -> None:
    """Stop requester and stream owner do not share a registry: DB still converges."""
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    action, claimed_action, _owner_id, session_id, user_id = await prepare_claimed_send_action(sessions)

    try:
        usecase = StopPersistedStreamUseCase(
            create_runtime_write_uow(sessions),
            _NeverResolvingRegistry(),
            stop_wait=timedelta(0),
            poll_seconds=0,
        )

        response = await usecase.execute(
            StopPersistedStreamUseCaseRequest(
                session_id=session_id,
                assistant_message_id=action.assistant_message_id,
                user_id=user_id,
                action_id=action.action_id,
            )
        )
    finally:
        await engine.dispose()

    assert isinstance(response.result, StopPending)

    # Independently confirm the DB is the authoritative record of the stop intent:
    # a fresh UoW (a third "instance") observes STOP_REQUESTED regardless of the
    # registry outcome above.
    verify_engine = create_async_engine(integration_database_url)
    verify_sessions = async_sessionmaker(verify_engine, expire_on_commit=False)
    try:
        verify_uow = create_runtime_write_uow(verify_sessions)
        async with verify_uow:
            observed = await verify_uow.durable_action.get_action(action.action_id)
    finally:
        await verify_engine.dispose()
    assert observed is not None
    assert observed.stop_requested_at is not None
    assert claimed_action.stop_requested_at is None  # sanity: it was CLAIMED, not already stop-requested


@pytest.mark.asyncio
async def test_process_loss_after_stop_intent_still_converges_via_db_expiry(
    integration_database_url: str,
) -> None:
    """Registry-side signal never resolves (process loss); DB expiry still converges Stop."""
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    action, claimed_action, _owner_id, session_id, user_id = await prepare_claimed_send_action(
        sessions, lease_window="50 milliseconds"
    )
    barrier = asyncio.Barrier(2)

    async def owner_process_expires() -> None:
        # Simulate a reconciler that independently observes the owner process
        # disappeared (registry signal never resolved) and expires the action
        # via the durable settlement fallback path, not via the registry.
        await barrier.wait()
        await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger reconciler expiry for the real DB lease race
        await expire_action_with_fallback(
            uow=create_runtime_write_uow(sessions),
            action=claimed_action,
            result={"status": "process-loss-expired"},
        )

    try:
        # Run the Stop poll long enough (via repeated retries below) to observe
        # the terminal state once the concurrent expiry commits.
        stop_task = asyncio.create_task(_poll_until_terminal(sessions, action, session_id, user_id, barrier))
        await owner_process_expires()
        result = await stop_task
    finally:
        await engine.dispose()

    assert isinstance(result, TerminalActionSettlement)
    assert result.terminal_result == {"status": "process-loss-expired"}


async def _poll_until_terminal(
    sessions: async_sessionmaker[Any],
    action: NewDurableAction,
    session_id: SessionId,
    user_id: UserId,
    barrier: asyncio.Barrier,
) -> object:
    """Repeatedly issue Stop requests until a terminal result is observed.

    Mirrors a caller retrying Stop against durable state after the initial
    stop-pending response, since the registry-side signal (process loss) never
    resolves and only DB-side reconciliation can settle the action.
    """
    await barrier.wait()
    deadline_attempts = 100
    for _ in range(deadline_attempts):
        uow = create_runtime_write_uow(sessions)
        usecase = StopPersistedStreamUseCase(
            uow,
            _NeverResolvingRegistry(),
            stop_wait=timedelta(0),
            poll_seconds=0,
        )
        response = await usecase.execute(
            StopPersistedStreamUseCaseRequest(
                session_id=session_id,
                assistant_message_id=action.assistant_message_id,
                user_id=user_id,
                action_id=action.action_id,
            )
        )
        if isinstance(response.result, TerminalActionSettlement):
            return response.result
        await asyncio.sleep(0.05)
    raise AssertionError("stop polling did not converge to a terminal settlement in time")
