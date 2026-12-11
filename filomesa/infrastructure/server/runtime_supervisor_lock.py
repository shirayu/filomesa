"""Lock-owned linearization point for public runtime supervisor start/stop calls."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent
from filomesa.domain.value_objects.runtime_supervisor import RuntimeSupervisorState

type SupervisorAttemptObserver = Callable[[SupervisorEvent], None]
type SupervisorTransitionObserver = Callable[[RuntimeSupervisorState, SupervisorEvent, str | None, int], None]


class RuntimeSupervisorLock:
    """Serializes public start/stop calls behind a single lock acquisition order.

    The lock only guards the pure state transition (ownership reservation).
    I/O (provider calls, database access, subprocess start/stop) must run
    after the lock has been released, using the returned state snapshot.
    """

    def __init__(
        self,
        initial_state: RuntimeSupervisorState | None = None,
        *,
        attempt_observer: SupervisorAttemptObserver | None = None,
        transition_observer: SupervisorTransitionObserver | None = None,
    ) -> None:
        self._lock = asyncio.Lock()
        self._state = initial_state if initial_state is not None else RuntimeSupervisorState()
        self._attempt_observer = attempt_observer
        self._transition_observer = transition_observer

    async def consume(
        self,
        event: SupervisorEvent,
        *,
        cause: str | None = None,
        resource_count: int = 0,
    ) -> RuntimeSupervisorState:
        """Acquire the linearization lock, apply the transition, and release it.

        No I/O may be awaited while holding the lock: the body between
        acquisition and release is limited to the synchronous pure transition.
        """
        if self._attempt_observer is not None:
            self._attempt_observer(event)
        async with self._lock:
            if self._transition_observer is not None:
                self._transition_observer(self._state, event, cause, resource_count)
            self._state = self._state.consume(event, cause=cause, resource_count=resource_count)
            return self._state
