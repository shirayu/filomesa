"""Tests for InProcessMaintenanceScheduler."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJob,
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
)
from filomesa.infrastructure.maintenance.scheduler import InProcessMaintenanceScheduler


class MockJob(MaintenanceJob):
    """Mock maintenance job for testing."""

    def __init__(
        self,
        name: str,
        should_fail: bool = False,
        block_until_released: bool = False,
        result_status: MaintenanceJobStatus = MaintenanceJobStatus.SUCCESS,
    ) -> None:
        self._name = name
        self.should_fail = should_fail
        self.block_until_released = block_until_released
        self.result_status = result_status
        self.run_count = 0
        self.last_context = None
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()

    @property
    def name(self) -> str:
        return self._name

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        self.run_count += 1
        self.last_context = context
        self.started.set()
        if self.block_until_released:
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.cancelled.set()
                raise
        if self.should_fail:
            raise RuntimeError("Job failed deliberately")
        return MaintenanceJobResult(status=self.result_status, processed_count=1)


@pytest.mark.asyncio
async def test_scheduler_enabled_disabled() -> None:
    """Test that disabled jobs are not scheduled or executed."""
    scheduler = InProcessMaintenanceScheduler()
    job1 = MockJob("job1")
    job2 = MockJob("job2")

    scheduler.register(
        job1,
        enabled=True,
        interval_seconds=1,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )
    scheduler.register(
        job2,
        enabled=False,
        interval_seconds=1,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )

    scheduler.start()
    await job1.started.wait()
    await scheduler.stop()

    assert job1.run_count >= 1
    assert job2.run_count == 0


def test_scheduler_rejects_duplicate_job_names() -> None:
    """Registering the same job name twice is a configuration error."""
    scheduler = InProcessMaintenanceScheduler()
    scheduler.register(
        MockJob("job"),
        enabled=True,
        interval_seconds=1,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )

    with pytest.raises(AppException) as exc_info:
        scheduler.register(
            MockJob("job"),
            enabled=True,
            interval_seconds=1,
            startup_delay_seconds=0,
            timeout_seconds=5,
        )

    assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR


@pytest.mark.asyncio
async def test_scheduler_start_after_stop_is_noop() -> None:
    """Once stopped, the scheduler refuses to start new loops."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(
        job,
        enabled=True,
        interval_seconds=1,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )

    await scheduler.stop()
    scheduler.start()

    assert job.run_count == 0


@pytest.mark.asyncio
async def test_scheduler_startup_delay() -> None:
    """Test that job execution is delayed by startup_delay_seconds."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")

    scheduler.register(job, enabled=True, interval_seconds=10, startup_delay_seconds=1, timeout_seconds=5)
    delay_started = asyncio.Event()
    release_delay = asyncio.Event()
    interval_started = asyncio.Event()
    original_sleep = asyncio.sleep
    sleep_calls = 0

    async def controlled_sleep(_: float) -> None:
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls == 1:
            delay_started.set()
            await release_delay.wait()
            return
        interval_started.set()
        await original_sleep(0)
        await asyncio.Future[None]()

    with patch.object(asyncio, "sleep", controlled_sleep):
        loop_task = asyncio.create_task(
            scheduler._run_job_loop(job, scheduler._jobs[job.name][1]),
        )
        await delay_started.wait()
        assert job.run_count == 0
        release_delay.set()
        await job.started.wait()
        await interval_started.wait()
        loop_task.cancel()
        await loop_task


@pytest.mark.asyncio
async def test_scheduler_stop_cancels_startup_delay() -> None:
    """Stopping during startup delay cancels the loop before the job runs."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(
        job,
        enabled=True,
        interval_seconds=10,
        startup_delay_seconds=10,
        timeout_seconds=5,
    )

    scheduler.start()
    await scheduler.stop()

    assert job.run_count == 0


@pytest.mark.asyncio
async def test_scheduler_startup_delay_cancellation_returns_without_running_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")

    async def cancelled_sleep(delay: float) -> None:
        assert delay == 10
        raise asyncio.CancelledError

    monkeypatch.setattr("filomesa.infrastructure.maintenance.scheduler.asyncio.sleep", cancelled_sleep)

    await scheduler._run_job_loop(
        job,
        {"interval_seconds": 10, "startup_delay_seconds": 10, "timeout_seconds": 5},
    )

    assert job.run_count == 0


@pytest.mark.asyncio
async def test_scheduler_stop_handles_multiple_loop_tasks() -> None:
    """Stopping walks every active loop task."""
    scheduler = InProcessMaintenanceScheduler()
    for name in ("job1", "job2"):
        scheduler.register(
            MockJob(name),
            enabled=True,
            interval_seconds=10,
            startup_delay_seconds=10,
            timeout_seconds=5,
        )

    scheduler.start()
    await scheduler.stop()

    assert all(task.done() for task in scheduler._loop_tasks)


@pytest.mark.asyncio
async def test_scheduler_stop_ignores_completed_loop_task() -> None:
    """Completed loop tasks are not cancelled again during stop."""
    scheduler = InProcessMaintenanceScheduler()

    async def done() -> None:
        return None

    task = asyncio.create_task(done())
    await task
    scheduler._loop_tasks.append(task)

    await scheduler.stop()

    assert task.done()
    assert not task.cancelled()


@pytest.mark.asyncio
async def test_scheduler_loop_exits_when_already_stopping() -> None:
    """The job loop exits immediately if stop has already begun."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(
        job,
        enabled=True,
        interval_seconds=1,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )
    await scheduler.stop()

    # start() is a no-op after stop(); job must not run
    scheduler.start()

    assert job.run_count == 0


@pytest.mark.asyncio
async def test_scheduler_loop_exits_via_while_condition() -> None:
    """The job loop exits through the while condition when is_stopping becomes true mid-loop."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(
        job,
        enabled=True,
        interval_seconds=0,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )
    # Run the loop directly while is_stopping is already True so the while
    # condition evaluates to False on the first check and the function returns
    # through the ->exit branch without entering the body.
    scheduler._stopping = True
    await scheduler._run_job_loop(job, {"interval_seconds": 0, "startup_delay_seconds": 0, "timeout_seconds": 5})

    assert job.run_count == 0


@pytest.mark.asyncio
async def test_scheduler_interval() -> None:
    """Test that job runs at the specified interval."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(job, enabled=True, interval_seconds=1, startup_delay_seconds=0, timeout_seconds=5)
    interval_waits = 0
    enough_runs = asyncio.Event()
    original_sleep = asyncio.sleep

    async def controlled_sleep(_: float) -> None:
        nonlocal interval_waits
        interval_waits += 1
        if interval_waits == 3:
            scheduler._stopping = True
            enough_runs.set()
        await original_sleep(0)

    with patch.object(asyncio, "sleep", controlled_sleep):
        loop_task = asyncio.create_task(
            scheduler._run_job_loop(job, scheduler._jobs[job.name][1]),
        )
        await enough_runs.wait()
        await loop_task

    assert job.run_count == 3


@pytest.mark.asyncio
async def test_scheduler_concurrency_lock() -> None:
    """Test that a job tick is skipped if the job is already running from the previous tick."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(job, enabled=True, interval_seconds=1, startup_delay_seconds=0, timeout_seconds=5)
    first_interval = asyncio.Event()
    release_first_interval = asyncio.Event()
    second_interval = asyncio.Event()
    original_sleep = asyncio.sleep
    sleep_calls = 0

    async def controlled_sleep(_: float) -> None:
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls == 1:
            first_interval.set()
            await release_first_interval.wait()
            return
        second_interval.set()
        await original_sleep(0)

    with patch.object(asyncio, "sleep", controlled_sleep):
        loop_task = asyncio.create_task(
            scheduler._run_job_loop(job, scheduler._jobs[job.name][1]),
        )
        await job.started.wait()
        await first_interval.wait()
        async with scheduler._job_locks[job.name]:
            release_first_interval.set()
            await second_interval.wait()
            assert job.run_count == 1
            scheduler._stopping = True
        await loop_task

    assert job.run_count == 1


@pytest.mark.asyncio
async def test_scheduler_timeout() -> None:
    """Test that job is cancelled on timeout and scheduler remains functional."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job", block_until_released=True)

    scheduler.register(job, enabled=True, interval_seconds=1, startup_delay_seconds=0, timeout_seconds=1)
    original_sleep = asyncio.sleep

    async def controlled_timeout(
        coro: Coroutine[Any, Any, MaintenanceJobResult],
        **_: object,
    ) -> MaintenanceJobResult:
        task = asyncio.create_task(coro)
        await original_sleep(0)
        await job.started.wait()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        raise TimeoutError

    with patch(
        "filomesa.infrastructure.maintenance.scheduler.asyncio.wait_for",
        new=controlled_timeout,
    ):
        await scheduler._run_job_once(job, 1)

    assert job.run_count == 1
    assert job.cancelled.is_set()


@pytest.mark.asyncio
async def test_scheduler_exception_isolation() -> None:
    """Test that job exceptions do not crash the scheduler."""
    scheduler = InProcessMaintenanceScheduler()

    class FailsOnceJob(MockJob):
        async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
            result = await super().run(context)
            if self.run_count == 1:
                raise RuntimeError("Job failed deliberately")
            return result

    job = FailsOnceJob("job")
    scheduler.register(job, enabled=True, interval_seconds=1, startup_delay_seconds=0, timeout_seconds=5)
    first_interval = asyncio.Event()
    release_first_interval = asyncio.Event()
    second_interval = asyncio.Event()
    original_sleep = asyncio.sleep
    sleep_calls = 0

    async def controlled_sleep(_: float) -> None:
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls == 1:
            first_interval.set()
            await release_first_interval.wait()
            return
        second_interval.set()
        await original_sleep(0)

    with patch.object(asyncio, "sleep", controlled_sleep):
        loop_task = asyncio.create_task(
            scheduler._run_job_loop(job, scheduler._jobs[job.name][1]),
        )
        await first_interval.wait()
        release_first_interval.set()
        await second_interval.wait()
        assert job.run_count == 2
        scheduler._stopping = True
        await loop_task

    assert job.run_count == 2


@pytest.mark.asyncio
async def test_scheduler_run_once_without_timeout() -> None:
    """timeout_seconds=0 executes the job without asyncio.wait_for."""
    scheduler = InProcessMaintenanceScheduler()
    job = MockJob("job")
    scheduler.register(
        job,
        enabled=True,
        interval_seconds=60,
        startup_delay_seconds=0,
        timeout_seconds=0,
    )

    scheduler.start()
    await job.started.wait()
    await scheduler.stop()

    assert job.run_count == 1


@pytest.mark.asyncio
async def test_scheduler_graceful_shutdown() -> None:
    """Test that active jobs are allowed to complete during shutdown grace period."""
    scheduler = InProcessMaintenanceScheduler(shutdown_grace_seconds=2.0)
    job = MockJob("job", block_until_released=True)

    scheduler.register(
        job,
        enabled=True,
        interval_seconds=10,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )

    scheduler.start()
    await job.started.wait()
    job.release.set()
    await scheduler.stop()

    assert job.run_count == 1
    assert scheduler._tasks == set()


@pytest.mark.asyncio
async def test_scheduler_shutdown_timeout_cancellation() -> None:
    """Test that jobs exceeding grace period are cancelled on shutdown."""
    scheduler = InProcessMaintenanceScheduler(shutdown_grace_seconds=0.2)
    job = MockJob("job", block_until_released=True)

    scheduler.register(
        job,
        enabled=True,
        interval_seconds=10,
        startup_delay_seconds=0,
        timeout_seconds=5,
    )

    scheduler.start()
    await job.started.wait()
    with patch(
        "filomesa.infrastructure.maintenance.supervisor.asyncio.wait",
        new=AsyncMock(return_value=(set(), set(scheduler._tasks))),
    ):
        await scheduler.stop()

    assert job.run_count == 1
    assert scheduler._loop_tasks[0].done()
    assert not scheduler._loop_tasks[0].cancelled()
    assert job.cancelled.is_set()
