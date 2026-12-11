"""In-process maintenance scheduler implementation."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJob,
    MaintenanceJobContext,
)
from filomesa.infrastructure.config.maintenance import DEFAULT_SHUTDOWN_GRACE_SECONDS
from filomesa.infrastructure.maintenance.supervisor import AsyncTaskSupervisor

logger = logging.getLogger(__name__)


class InProcessMaintenanceScheduler(AsyncTaskSupervisor):
    """In-process scheduler that executes registered maintenance jobs at intervals."""

    # lint: primitive-type-exempt - asyncio.wait timeout requires sub-second float precision in tests
    def __init__(self, shutdown_grace_seconds: float = DEFAULT_SHUTDOWN_GRACE_SECONDS) -> None:
        """Initialize the scheduler."""
        super().__init__(shutdown_grace_seconds=shutdown_grace_seconds)
        self._jobs: dict[str, tuple[MaintenanceJob, dict[str, Any]]] = {}
        self._job_locks: dict[str, asyncio.Lock] = {}
        self._loop_tasks: list[asyncio.Task[None]] = []

    def register(
        self,
        job: MaintenanceJob,
        *,
        enabled: bool,
        interval_seconds: DurationSeconds,
        startup_delay_seconds: DurationSeconds,
        timeout_seconds: DurationSeconds,
    ) -> None:
        """Register a maintenance job with its settings.

        Args:
            job: The maintenance job instance.
            enabled: Whether the job is enabled.
            interval_seconds: Interval between runs in seconds.
            startup_delay_seconds: Delay before the first run in seconds.
            timeout_seconds: Timeout for each job execution in seconds.
        """
        if job.name in self._jobs:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                f"Job with name '{job.name}' is already registered.",
            )

        self._jobs[job.name] = (
            job,
            {
                "enabled": enabled,
                "interval_seconds": interval_seconds,
                "startup_delay_seconds": startup_delay_seconds,
                "timeout_seconds": timeout_seconds,
            },
        )
        self._job_locks[job.name] = asyncio.Lock()
        logger.info("Registered maintenance job '%s'", job.name)

    def start(self) -> None:
        """Start the scheduler loops for all enabled jobs."""
        if self._stopping:
            logger.warning("Cannot start scheduler after it has been stopped.")
            return

        for name, (job, settings) in self._jobs.items():
            if not settings["enabled"]:
                logger.info("Job '%s' is disabled, skipping scheduling.", name)
                continue

            loop_task = asyncio.create_task(
                self._run_job_loop(job, settings),
                name=f"scheduler_loop_{name}",
            )
            self._register_task(loop_task)
            self._loop_tasks.append(loop_task)
            logger.info(
                "Scheduled job '%s' (interval: %d s, delay: %d s)",
                name,
                settings["interval_seconds"],
                settings["startup_delay_seconds"],
            )

    async def stop(self) -> None:
        """Stop the scheduler and cancel all pending loops, then wait for active jobs."""
        logger.info("Stopping InProcessMaintenanceScheduler...")
        for task in self._loop_tasks:
            if not task.done():
                task.cancel()

        await super().stop()

    async def _run_job_loop(self, job: MaintenanceJob, settings: dict[str, Any]) -> None:
        interval = settings["interval_seconds"]
        delay = settings["startup_delay_seconds"]
        timeout = settings["timeout_seconds"]

        if delay > 0:
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                logger.info("Job loop for '%s' cancelled during startup delay.", job.name)
                return

        while not self.is_stopping:
            start_time = asyncio.get_event_loop().time()

            job_task = asyncio.create_task(
                self._run_job_once(job, timeout),
                name=f"job_run_{job.name}",
            )
            self._register_task(job_task)

            try:
                await job_task
            except asyncio.CancelledError:
                logger.info("Job loop for '%s' received CancelledError.", job.name)
                break

            elapsed = asyncio.get_event_loop().time() - start_time
            sleep_time = max(0.0, float(interval) - elapsed)

            try:
                await asyncio.sleep(sleep_time)
            except asyncio.CancelledError:
                logger.info("Job loop for '%s' sleep cancelled.", job.name)
                break

    async def _run_job_once(
        self,
        job: MaintenanceJob,
        timeout_seconds: DurationSeconds,
    ) -> None:
        if self._job_locks[job.name].locked():
            logger.info("Job '%s' is already running. Skipping this tick.", job.name)
            return

        async with self._job_locks[job.name]:
            maintenance_run_token = f"run_{uuid.uuid4().hex[:8]}"
            context = MaintenanceJobContext(
                started_at=datetime.now(UTC),
                maintenance_run_token=maintenance_run_token,
            )
            logger.info("Starting maintenance job '%s' (Run ID: %s)", job.name, maintenance_run_token)

            try:
                if timeout_seconds > 0:
                    result = await asyncio.wait_for(job.run(context), timeout=float(timeout_seconds))
                else:
                    result = await job.run(context)

                logger.info(
                    "Job '%s' (Run ID: %s) completed. Status: %s, Processed: %d, Errors: %d, Message: %s",
                    job.name,
                    maintenance_run_token,
                    result.status,
                    result.processed_count,
                    result.error_count,
                    result.message or "None",
                    extra={
                        "job_name": job.name,
                        "run_id": maintenance_run_token,
                        "status": result.status.value,
                        "processed_count": result.processed_count,
                        "error_count": result.error_count,
                        "summary": (result.summary.model_dump(mode="json") if result.summary is not None else None),
                    },
                )
            except TimeoutError:
                logger.error(
                    "Job '%s' (Run ID: %s) timed out after %d seconds.",
                    job.name,
                    maintenance_run_token,
                    timeout_seconds,
                )
            except asyncio.CancelledError:
                logger.warning(
                    "Job '%s' (Run ID: %s) was cancelled.",
                    job.name,
                    maintenance_run_token,
                )
                raise
            except Exception:
                logger.exception(
                    "Job '%s' (Run ID: %s) failed with exception.",
                    job.name,
                    maintenance_run_token,
                )
