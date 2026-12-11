"""Request-scoped lease renewal and durable stop observation."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from threading import Lock

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionState,
    HeartbeatState,
    ProcessReadyEvent,
)

_HEARTBEAT_INTERVAL_SECONDS = 5.0  # lint: policy-default-exempt - renews a fixed 30-second protocol lease

UnitOfWorkFactory = Callable[[], UnitOfWorkInterface]


class DurableActionHeartbeat:
    """Own exactly one lease-renewal task for one claimed action."""

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        action: DurableActionRecord,
        interval_seconds: float = _HEARTBEAT_INTERVAL_SECONDS,
    ) -> None:
        if action.claim_owner_id is None or action.fence is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Heartbeat requires a claimed durable action",
            )
        self._uow_factory = uow_factory
        self._action = action
        self._owner_id = action.claim_owner_id
        self._fence = action.fence
        self._interval_seconds = interval_seconds
        self._state = HeartbeatState.NEW
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._signal_event = asyncio.Event()
        self._signal: ProcessReadyEvent | None = None
        self._failure: BaseException | None = None
        self._terminalizing = False
        self._transition_lock = Lock()

    @property
    def state(self) -> HeartbeatState:
        return self._state

    @property
    def failure(self) -> BaseException | None:
        return self._failure

    @property
    def active_worker_count(self) -> int:
        task = self._task
        if task is None or task.done():
            return 0
        return 1

    def start(self) -> None:
        with self._transition_lock:
            if self._state != HeartbeatState.NEW:
                raise AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "Durable action heartbeat can only be started once",
                )
            self._state = HeartbeatState.RUNNING
            self._task = asyncio.ensure_future(self._run())
            self._task.set_name(f"durable-action-heartbeat:{self._action.action_id}")

    def begin_terminalization(self) -> None:
        self._terminalizing = True

    async def wait_for_signal(self) -> ProcessReadyEvent:
        await self._signal_event.wait()
        assert self._signal is not None
        return self._signal

    async def stop(self) -> None:
        with self._transition_lock:
            if self._state == HeartbeatState.NEW:
                self._state = HeartbeatState.STOPPED
                return
            if self._state == HeartbeatState.STOPPED:
                return
            if self._state == HeartbeatState.RUNNING:
                self._state = HeartbeatState.STOPPING
            self._stop_event.set()
            task = self._task
        if task is not None:
            await task
        with self._transition_lock:
            if self._failure is None and self._state == HeartbeatState.STOPPING:
                self._state = HeartbeatState.STOPPED

    async def _run(self) -> None:
        try:
            while not self._stop_event.is_set():
                if not await self._tick():
                    return
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self._interval_seconds)
                except TimeoutError:
                    pass
        except BaseException as error:
            if isinstance(error, asyncio.CancelledError):
                raise
            self._fail(ProcessReadyEvent.TERMINAL_DB_FAILURE, failure=error)

    async def _tick(self) -> bool:
        async with self._uow_factory() as uow:
            action = await uow.durable_action.get_action(self._action.action_id)
            if action is None or not self._same_claim(action):
                if self._terminalizing and action is not None and action.state == DurableActionState.CLOSED:
                    return True
                self._fail(ProcessReadyEvent.LEASE_LOSS)
                return False
            if action.state == DurableActionState.STOP_REQUESTED:
                self._publish(ProcessReadyEvent.DURABLE_STOP)
            renewed = await uow.durable_action.renew_action(
                action_id=self._action.action_id,
                owner_id=self._owner_id,
                fence=self._fence,
            )
            if not renewed:
                self._fail(ProcessReadyEvent.LEASE_LOSS)
                return False
            await uow.commit()
        return True

    def _same_claim(self, action: DurableActionRecord) -> bool:
        return (
            action.claim_owner_id == self._action.claim_owner_id
            and action.fence == self._action.fence
            and action.state in (DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)
        )

    def _publish(self, signal: ProcessReadyEvent) -> None:
        if self._signal is None or _signal_priority(signal) < _signal_priority(self._signal):
            self._signal = signal
            self._signal_event.set()

    def _fail(self, signal: ProcessReadyEvent, *, failure: BaseException | None = None) -> None:
        with self._transition_lock:
            if self._failure is None and failure is not None:
                self._failure = failure
            self._state = HeartbeatState.FAILED
            self._publish(signal)


def _signal_priority(signal: ProcessReadyEvent) -> int:
    if signal == ProcessReadyEvent.LEASE_LOSS:
        return 0
    if signal == ProcessReadyEvent.TERMINAL_DB_FAILURE:
        return 1
    return 2
