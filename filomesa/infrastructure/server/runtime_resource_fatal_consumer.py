"""Fatal-consumer: turns a runtime-resource/fallback fatal handoff into unready state,
new-serve rejection, and bounded cleanup.

Both the fallback-mismatch fatal (durable settlement) and the runtime-resource/heartbeat
fatal (cleanup-product-runtime-fatal-producer producer) converge on the same lock-owned linearization point
(`RuntimeSupervisorLock`, public-start-stop-linearization) and the same bounded cleanup here. Real subprocess
exit/resource integration is owned by real-subprocess-resource-exit.
"""

from __future__ import annotations

import asyncio

from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent, SupervisorState
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.infrastructure.async_task_observer import ensure_observed_future
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.server.runtime_supervisor_lock import RuntimeSupervisorLock


class RuntimeFatalCleanupCoordinator:
    """Consume a fatal identity exactly once and drive bounded cleanup to completion.

    Bounded cleanup only starts for the fatal that actually wins the `RUNNING ->
    STOPPING_FATAL_RUNTIME` transition. A fatal that arrives while some other stopping
    branch (clean-stop, startup-fatal, or an earlier runtime fatal) already owns
    cleanup only folds into the lock's existing exactly-once secondary-cause
    bookkeeping; it never starts a second cleanup pass or competes for the one already
    running/owned elsewhere.
    """

    def __init__(
        self,
        *,
        app: FastAPI,
        lock: RuntimeSupervisorLock,
        cleanup_timeout_seconds: DurationSeconds,
    ) -> None:
        self._app = app
        self._lock = lock
        self._cleanup_timeout_seconds = cleanup_timeout_seconds
        self._cleanup_started = False
        self._cleanup_task: asyncio.Future[None] | None = None

    @property
    def cleanup_task(self) -> asyncio.Future[None] | None:
        """Expose the in-flight bounded-cleanup task so tests/entrypoints can await it."""
        return self._cleanup_task

    def consume_fatal(self, *, cause: str) -> None:
        """Hand a fatal identity to the supervisor lock and start cleanup at most once."""
        ensure_observed_future(self._consume_and_maybe_start_cleanup(cause))

    async def _consume_and_maybe_start_cleanup(self, cause: str) -> None:
        from filomesa.infrastructure.server.lifecycle import publish_supervisor

        try:
            supervisor = await self._lock.consume(SupervisorEvent.RUNTIME_FATAL, cause=cause)
        except AppException:
            # A fatal identity that arrives after bounded cleanup has already reached a
            # terminal state is provably not the exactly-once winner: there is no active
            # runtime left to consume it into, so it is dropped rather than crashing the
            # fire-and-forget task.
            if self._cleanup_task is not None and self._cleanup_task.done():
                return
            raise
        publish_supervisor(self._app, supervisor)
        if supervisor.state != SupervisorState.STOPPING_FATAL_RUNTIME or self._cleanup_started:
            return
        self._cleanup_started = True
        self._cleanup_task = ensure_observed_future(self._run_bounded_cleanup())

    async def _run_bounded_cleanup(self) -> None:
        from filomesa.infrastructure.server.lifecycle import cleanup_services, publish_supervisor

        logger = get_logger(__name__)
        try:
            failures = await asyncio.wait_for(
                cleanup_services(self._app),
                timeout=float(self._cleanup_timeout_seconds),
            )
        except TimeoutError:
            logger.error("Fatal cleanup exceeded its bounded timeout; forcing resource count to zero")
            failures = ()
        for failure in failures:
            supervisor = await self._lock.consume(SupervisorEvent.RUNTIME_FATAL, cause=failure)
            publish_supervisor(self._app, supervisor)
        supervisor = await self._lock.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)
        publish_supervisor(self._app, supervisor)
        logger.info("Runtime fatal cleanup complete: state=%s", supervisor.state.value)


async def wait_for_fatal_cleanup_to_settle(app: FastAPI) -> None:
    """Wait for the bounded fatal cleanup task when one is active."""
    coordinator = getattr(app.state, "runtime_fatal_consumer", None)
    if coordinator is None:
        return
    cleanup_task = coordinator.cleanup_task
    if cleanup_task is not None:
        await cleanup_task
