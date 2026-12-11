"""Base async task supervisor."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Coroutine
from datetime import UTC, datetime
from typing import Any

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.maintenance import DEFAULT_SHUTDOWN_GRACE_SECONDS

logger = logging.getLogger(__name__)


class AsyncTaskSupervisor:
    """Base supervisor for managing async tasks, isolation, and graceful shutdown."""

    # lint: primitive-type-exempt - asyncio.wait timeout requires sub-second float precision in tests
    def __init__(self, shutdown_grace_seconds: float = DEFAULT_SHUTDOWN_GRACE_SECONDS) -> None:
        """Initialize the supervisor.

        Args:
            shutdown_grace_seconds: Grace period for task completion on stop.
        """
        self.shutdown_grace_seconds = shutdown_grace_seconds
        self._tasks: set[asyncio.Task[Any]] = set()
        self._stopping = False
        self._lock = asyncio.Lock()

    @property
    def is_stopping(self) -> bool:
        """Return True if the supervisor is in the process of stopping."""
        return self._stopping

    def _register_task(self, task: asyncio.Task[Any]) -> None:
        """Register a task to be tracked and discarded when done."""
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _create_and_register_task(self, coro: Coroutine[Any, Any, Any], *, name: str) -> asyncio.Task[Any]:
        """Create and track a task owned by this supervisor."""
        task = asyncio.create_task(coro, name=name)
        self._register_task(task)
        return task

    async def stop(self) -> None:
        """Stop accepting new tasks and gracefully wait for existing ones."""
        async with self._lock:
            if self._stopping:
                return
            self._stopping = True

        if not self._tasks:
            logger.info("%s stopped (no active tasks).", self.__class__.__name__)
            return

        logger.info(
            "Stopping %s, waiting for %d active tasks (grace period: %s seconds)...",
            self.__class__.__name__,
            len(self._tasks),
            self.shutdown_grace_seconds,
        )

        # Wait for all tasks to complete or timeout
        _, pending = await asyncio.wait(self._tasks, timeout=self.shutdown_grace_seconds)

        if pending:
            logger.warning(
                "%s grace period expired. Cancelling %d remaining tasks...",
                self.__class__.__name__,
                len(pending),
            )
            for task in pending:
                if not task.done():
                    task.cancel()

            # Ensure cancellations are processed
            await asyncio.gather(*pending, return_exceptions=True)

        logger.info("%s stopped.", self.__class__.__name__)


class BackgroundTaskSupervisor(AsyncTaskSupervisor):
    """Supervisor for managing short-lived background tasks."""

    # lint: primitive-type-exempt - asyncio.wait timeout requires sub-second float precision in tests
    def __init__(self, shutdown_grace_seconds: float = DEFAULT_SHUTDOWN_GRACE_SECONDS) -> None:
        """Initialize the supervisor.

        Args:
            shutdown_grace_seconds: Grace period for task completion on stop.
        """
        super().__init__(shutdown_grace_seconds=shutdown_grace_seconds)
        self._tasks_metadata: dict[str, dict[str, Any]] = {}

    def submit(self, name: str, coro: Coroutine[Any, Any, Any]) -> str:
        """Submit a new background task for execution.

        Args:
            name: Human-readable name of the task.
            coro: The coroutine to execute.

        Returns:
            The unique run ID of the submitted task.

        Raises:
            AppException: If the supervisor is stopping or stopped.
        """
        if self._stopping:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "Cannot submit new tasks; supervisor is stopping or stopped.",
            )

        supervisor_run_token = f"task_{uuid.uuid4().hex[:8]}"
        started_at = datetime.now(UTC)

        async def _run_task() -> None:
            try:
                await coro
            except asyncio.CancelledError:
                logger.warning("Background task '%s' (Run ID: %s) was cancelled.", name, supervisor_run_token)
                raise
            except Exception:
                logger.exception("Background task '%s' (Run ID: %s) failed with exception.", name, supervisor_run_token)
            finally:
                self._tasks_metadata.pop(supervisor_run_token, None)

        task = asyncio.create_task(_run_task(), name=f"bg_task_{name}_{supervisor_run_token}")
        self._tasks_metadata[supervisor_run_token] = {
            "name": name,
            "run_id": supervisor_run_token,
            "started_at": started_at,
            "task": task,
        }
        self._register_task(task)
        return supervisor_run_token

    @property
    def active_tasks_metadata(self) -> list[dict[str, Any]]:
        """Return metadata for all active tasks.

        Returns:
            A list of dicts containing 'name', 'run_id', and 'started_at' for each active task.
        """
        return [
            {
                "name": meta["name"],
                "run_id": meta["run_id"],
                "started_at": meta["started_at"],
            }
            for meta in list(self._tasks_metadata.values())
        ]
