"""Unit coverage for request-scoped durable action heartbeat ownership."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionCorrelation, DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    HeartbeatState,
    ProcessReadyEvent,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat, _signal_priority
from tests.factories import (
    make_action_fence,
)
from tests.unit.stubs.durable_action_repository import StubDurableActionRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class FailingDurableActionRepository(StubDurableActionRepository):
    def __init__(self, error: Exception) -> None:
        super().__init__()
        self._error = error

    async def get_action(self, identity: uuid.UUID | DurableActionCorrelation) -> DurableActionRecord | None:
        raise self._error


def _claimed_action() -> DurableActionRecord:
    now = datetime.now(UTC)
    assistant_message_id = uuid.uuid4()
    return DurableActionRecord(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            assistant_message_id=assistant_message_id,
            user_message_id=uuid.uuid4(),
            parent_message_id=None,
        ),
        target_digest="digest",
        assistant_message_id=assistant_message_id,
        base_revision=1,
        opened_revision=2,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
        state=DurableActionState.CLAIMED,
        claim_deadline=now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        lease_deadline=now + timedelta(seconds=30),
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=None,
    )


@pytest.mark.asyncio
async def test_start_creates_one_task_and_stop_joins_it() -> None:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    action = _claimed_action()
    durable.actions[action.action_id] = action
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)

    heartbeat.start()
    with pytest.raises(AppException):
        heartbeat.start()
    await asyncio.sleep(0)
    assert heartbeat.state == HeartbeatState.RUNNING
    assert heartbeat.active_worker_count == 1

    await heartbeat.stop()
    await heartbeat.stop()

    assert heartbeat.state == HeartbeatState.STOPPED
    assert heartbeat.active_worker_count == 0
    assert durable.actions[action.action_id].lease_deadline != action.lease_deadline
    with pytest.raises(AppException):
        heartbeat.start()


@pytest.mark.asyncio
async def test_stop_before_start_is_terminal_without_worker() -> None:
    action = _claimed_action()
    heartbeat = DurableActionHeartbeat(
        uow_factory=StubUnitOfWork,
        action=action,
        interval_seconds=60,
    )

    await heartbeat.stop()
    await heartbeat.stop()

    assert heartbeat.state == HeartbeatState.STOPPED
    assert heartbeat.active_worker_count == 0
    with pytest.raises(AppException):
        heartbeat.start()


@pytest.mark.asyncio
async def test_stop_handles_stopping_state_without_worker_task() -> None:
    action = _claimed_action()
    heartbeat = DurableActionHeartbeat(
        uow_factory=StubUnitOfWork,
        action=action,
        interval_seconds=60,
    )
    heartbeat._state = HeartbeatState.STOPPING

    await heartbeat.stop()

    assert heartbeat.state == HeartbeatState.STOPPED


@pytest.mark.asyncio
async def test_ticks_use_independent_unit_of_work_instances() -> None:
    durable = StubDurableActionRepository()
    action = _claimed_action()
    durable.actions[action.action_id] = action
    created: list[StubUnitOfWork] = []

    def make_uow() -> StubUnitOfWork:
        uow = StubUnitOfWork(durable_action=durable)
        created.append(uow)
        return uow

    heartbeat = DurableActionHeartbeat(uow_factory=make_uow, action=action, interval_seconds=60)

    heartbeat.start()
    await asyncio.sleep(0)
    await heartbeat.stop()

    assert len(created) == 1
    created[0].assert_committed()
    assert heartbeat.state == HeartbeatState.STOPPED
    assert heartbeat.active_worker_count == 0


@pytest.mark.asyncio
async def test_observes_cross_instance_durable_stop() -> None:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    action = _claimed_action()
    durable.actions[action.action_id] = action.model_copy(
        update={"state": DurableActionState.STOP_REQUESTED, "stop_requested_at": datetime.now(UTC)}
    )
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)

    heartbeat.start()

    assert await asyncio.wait_for(heartbeat.wait_for_signal(), timeout=1) == ProcessReadyEvent.DURABLE_STOP
    await heartbeat.stop()


@pytest.mark.asyncio
async def test_lease_loss_is_a_terminal_runtime_signal() -> None:
    uow = StubUnitOfWork()
    action = _claimed_action()
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)

    heartbeat.start()

    assert await asyncio.wait_for(heartbeat.wait_for_signal(), timeout=1) == ProcessReadyEvent.LEASE_LOSS
    assert heartbeat.state == HeartbeatState.FAILED
    await heartbeat.stop()
    assert heartbeat.state == HeartbeatState.FAILED
    assert heartbeat.active_worker_count == 0
    with pytest.raises(AppException):
        heartbeat.start()


@pytest.mark.asyncio
async def test_terminal_database_failure_keeps_original_failure_identity() -> None:
    first_error = RuntimeError("first database failure")
    durable = FailingDurableActionRepository(first_error)
    action = _claimed_action()
    durable.actions[action.action_id] = action
    heartbeat = DurableActionHeartbeat(
        uow_factory=lambda: StubUnitOfWork(durable_action=durable),
        action=action,
        interval_seconds=60,
    )

    heartbeat.start()

    assert await asyncio.wait_for(heartbeat.wait_for_signal(), timeout=1) == ProcessReadyEvent.TERMINAL_DB_FAILURE
    await heartbeat.stop()
    await heartbeat.stop()

    assert heartbeat.state == HeartbeatState.FAILED
    assert heartbeat.failure is first_error


@pytest.mark.asyncio
async def test_run_propagates_worker_cancellation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Task cancellation is lifecycle control, not a terminal database failure signal."""
    action = _claimed_action()
    heartbeat = DurableActionHeartbeat(
        uow_factory=StubUnitOfWork,
        action=action,
        interval_seconds=60,
    )

    async def cancelled_tick() -> bool:
        raise asyncio.CancelledError

    monkeypatch.setattr(heartbeat, "_tick", cancelled_tick)

    with pytest.raises(asyncio.CancelledError):
        await heartbeat._run()
    assert heartbeat.active_worker_count == 0


@pytest.mark.asyncio
async def test_heartbeat_run_tolerates_interval_timeout_before_next_tick(monkeypatch: pytest.MonkeyPatch) -> None:
    action = _claimed_action()
    heartbeat = DurableActionHeartbeat(uow_factory=StubUnitOfWork, action=action, interval_seconds=60)
    ticks = 0

    async def tick_once_then_stop() -> bool:
        nonlocal ticks
        ticks += 1
        return ticks == 1

    async def interval_timeout(awaitable: object, *, timeout: float) -> object:
        close = getattr(awaitable, "close", None)
        if callable(close):
            close()
        del timeout
        raise TimeoutError

    monkeypatch.setattr(heartbeat, "_tick", tick_once_then_stop)
    monkeypatch.setattr("filomesa.usecase.chat.durable_action_heartbeat.asyncio.wait_for", interval_timeout)

    await heartbeat._run()

    assert ticks == 2


def test_heartbeat_publish_keeps_existing_higher_priority_signal() -> None:
    action = _claimed_action()
    heartbeat = DurableActionHeartbeat(uow_factory=StubUnitOfWork, action=action, interval_seconds=60)

    heartbeat._publish(ProcessReadyEvent.TERMINAL_DB_FAILURE)
    heartbeat._publish(ProcessReadyEvent.DURABLE_STOP)

    assert heartbeat._signal == ProcessReadyEvent.TERMINAL_DB_FAILURE


@pytest.mark.asyncio
async def test_terminalization_accepts_closed_action_without_lease_loss() -> None:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    action = _claimed_action()
    durable.actions[action.action_id] = action.model_copy(update={"state": DurableActionState.CLOSED})
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)

    heartbeat.begin_terminalization()
    heartbeat.start()
    await asyncio.sleep(0)
    await heartbeat.stop()

    assert heartbeat.state == HeartbeatState.STOPPED
    assert heartbeat.failure is None


@pytest.mark.parametrize("field", ["claim_owner_id", "fence"])
def test_heartbeat_rejects_action_without_claim_identity(field: str) -> None:
    action = _claimed_action().model_copy(update={field: None})

    with pytest.raises(AppException, match="requires a claimed durable action"):
        DurableActionHeartbeat(uow_factory=StubUnitOfWork, action=action)


@pytest.mark.asyncio
async def test_claim_identity_change_is_lease_loss_without_renewal() -> None:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    action = _claimed_action()
    durable.actions[action.action_id] = action.model_copy(update={"claim_owner_id": uuid.uuid4()})
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)

    heartbeat.start()

    assert await asyncio.wait_for(heartbeat.wait_for_signal(), timeout=1) == ProcessReadyEvent.LEASE_LOSS
    assert heartbeat.state == HeartbeatState.FAILED
    assert durable.actions[action.action_id].lease_deadline == action.lease_deadline
    await heartbeat.stop()


@pytest.mark.asyncio
async def test_renewal_false_reports_lease_loss_after_matching_claim(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = StubUnitOfWork()
    durable = uow.durable_action
    action = _claimed_action()
    durable.actions[action.action_id] = action

    async def reject_renewal(*args: object, **kwargs: object) -> bool:
        return False

    monkeypatch.setattr(durable, "renew_action", reject_renewal)
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)

    heartbeat.start()

    assert await asyncio.wait_for(heartbeat.wait_for_signal(), timeout=1) == ProcessReadyEvent.LEASE_LOSS
    assert heartbeat.state == HeartbeatState.FAILED
    await heartbeat.stop()


def test_signal_priority_keeps_lease_loss_above_terminal_failure_and_stop() -> None:
    assert _signal_priority(ProcessReadyEvent.LEASE_LOSS) < _signal_priority(ProcessReadyEvent.TERMINAL_DB_FAILURE)
    assert _signal_priority(ProcessReadyEvent.TERMINAL_DB_FAILURE) < _signal_priority(ProcessReadyEvent.DURABLE_STOP)
