"""Cancellation-accounting checks for bounded stream cleanup."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.durable_runtime_contract import CleanupOutcomeStatus
from filomesa.usecase.chat.stream_persistence import (
    CleanupOutcome,
    _await_guarded_cleanup,
    run_bounded_cleanup,
)

logger = logging.getLogger(__name__)


def _make_supervisor() -> MagicMock:
    return MagicMock(spec=RuntimeResourceSupervisorInterface)


async def _run_cleanup(
    coro: Awaitable[Any],
    *,
    resource_count: int = 0,
    supervisor: RuntimeResourceSupervisorInterface | None = None,
    fatal_cause: str = "fatal-cause",
) -> CleanupOutcome[Any]:
    return await run_bounded_cleanup(
        coro,
        timeout_seconds=1,
        logger=logger,
        timeout_message="cleanup timed out",
        timeout_args=(),
        resource_count=resource_count,
        fatal_cause=fatal_cause,
        supervisor=supervisor,
    )


async def _immediate_timeout(awaitable: Coroutine[Any, Any, Any], *, timeout: float) -> Any:
    inner = asyncio.ensure_future(awaitable)
    await asyncio.sleep(0)
    inner.cancel()
    try:
        await inner
    except asyncio.CancelledError:
        pass
    raise TimeoutError


async def _cleanup_owner(
    cleanup_coro_factory: Callable[[asyncio.Event, asyncio.Event], Coroutine[Any, Any, Any]],
    *,
    recancel: bool,
    cleanup_started: asyncio.Event,
    release: asyncio.Event,
    resource_count: int = 0,
    supervisor: RuntimeResourceSupervisorInterface | None = None,
    fatal_cause: str = "fatal-cause",
) -> CleanupOutcome[Any]:
    outcome_box: list[CleanupOutcome[Any]] = []

    async def owner() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            outcome_box.append(
                await _run_cleanup(
                    cleanup_coro_factory(cleanup_started, release),
                    resource_count=resource_count,
                    supervisor=supervisor,
                    fatal_cause=fatal_cause,
                )
            )
            raise

    task = asyncio.create_task(owner())
    await asyncio.sleep(0)
    task.cancel()
    await cleanup_started.wait()
    if recancel:
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert task.cancelling() == 1
    return outcome_box[0]


@pytest.mark.parametrize("recancel", [False, True])
@pytest.mark.asyncio
async def test_cleanup_product_complete_preserves_primary_and_marks_secondary(recancel: bool) -> None:
    """cleanup.complete: primary preserved; status/recancel are recorded only as secondary."""
    started = asyncio.Event()
    release = asyncio.Event()

    def factory(started_event: asyncio.Event, release_event: asyncio.Event) -> Coroutine[Any, Any, Any]:
        async def cleanup() -> str:
            started_event.set()
            await release_event.wait()
            return "primary-value"

        return cleanup()

    outcome = await _cleanup_owner(factory, recancel=recancel, cleanup_started=started, release=release)

    assert outcome.status == CleanupOutcomeStatus.COMPLETE
    assert outcome.primary == "primary-value"
    assert outcome.recancelled is recancel


@pytest.mark.parametrize("recancel", [False, True])
@pytest.mark.asyncio
async def test_cleanup_product_failure_preserves_primary_and_marks_secondary(recancel: bool) -> None:
    """cleanup.failure: primary preserved (None); failure identity recorded only as secondary."""
    started = asyncio.Event()
    release = asyncio.Event()

    def factory(started_event: asyncio.Event, release_event: asyncio.Event) -> Coroutine[Any, Any, Any]:
        async def cleanup() -> None:
            started_event.set()
            await release_event.wait()
            raise RuntimeError("secondary cleanup failure")

        return cleanup()

    outcome = await _cleanup_owner(factory, recancel=recancel, cleanup_started=started, release=release)

    assert outcome.status == CleanupOutcomeStatus.FAILURE
    assert outcome.primary is None
    assert outcome.recancelled is recancel


@pytest.mark.parametrize("recancel", [False, True])
@pytest.mark.asyncio
async def test_cleanup_product_timeout_preserves_primary_and_marks_secondary(
    recancel: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """cleanup.timeout: primary preserved (None); timeout identity recorded only as secondary."""
    started = asyncio.Event()

    async def cleanup() -> None:
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)
    outcome_box: list[CleanupOutcome[Any]] = []

    async def owner() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            outcome_box.append(
                await run_bounded_cleanup(
                    cleanup(),
                    timeout_seconds=1,
                    logger=logger,
                    timeout_message="cleanup timed out",
                    timeout_args=(),
                    resource_count=0,
                    fatal_cause="fatal-cause",
                    supervisor=None,
                )
            )
            raise

    task = asyncio.create_task(owner())
    await asyncio.sleep(0)
    task.cancel()
    await started.wait()
    if recancel:
        task.cancel()
        await asyncio.sleep(0)
    with pytest.raises(asyncio.CancelledError):
        await task

    outcome = outcome_box[0]
    assert outcome.status == CleanupOutcomeStatus.TIMEOUT
    assert outcome.primary is None
    assert outcome.recancelled is recancel


@pytest.mark.asyncio
async def test_resource_fatal_emitted_once_on_timeout_with_outstanding_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """stream.resource-fatal: nonzero resource count on timeout emits fatal exactly once."""
    supervisor = _make_supervisor()

    async def cleanup() -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)
    outcome_box: list[CleanupOutcome[Any]] = []

    async def owner() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            outcome_box.append(
                await run_bounded_cleanup(
                    cleanup(),
                    timeout_seconds=1,
                    logger=logger,
                    timeout_message="cleanup timed out",
                    timeout_args=(),
                    resource_count=2,
                    fatal_cause="original-failure-identity",
                    supervisor=supervisor,
                )
            )
            raise

    task = asyncio.create_task(owner())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert outcome_box[0].status == CleanupOutcomeStatus.TIMEOUT
    supervisor.emit_runtime_resource_fatal.assert_called_once_with(cause="original-failure-identity")


@pytest.mark.asyncio
async def test_resource_fatal_not_emitted_when_resource_count_is_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    """stream.resource-fatal: a timeout with zero outstanding resources emits nothing."""
    supervisor = _make_supervisor()

    async def cleanup() -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)

    async def owner() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await run_bounded_cleanup(
                cleanup(),
                timeout_seconds=1,
                logger=logger,
                timeout_message="cleanup timed out",
                timeout_args=(),
                resource_count=0,
                fatal_cause="original-failure-identity",
                supervisor=supervisor,
            )
            raise

    task = asyncio.create_task(owner())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    supervisor.emit_runtime_resource_fatal.assert_not_called()


@pytest.mark.asyncio
async def test_timeout_with_outstanding_resources_without_supervisor_keeps_timeout_outcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """stream.resource-fatal: a missing process supervisor cannot replace timeout result."""

    async def cleanup() -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)

    outcome = await _run_cleanup(cleanup(), resource_count=2, supervisor=None)

    assert outcome.status == CleanupOutcomeStatus.TIMEOUT
    assert outcome.primary is None


@pytest.mark.asyncio
async def test_guarded_cleanup_returns_finished_task_value_after_owner_cancellation(
    caplog: pytest.LogCaptureFixture,
) -> None:
    guarded_task: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    guarded_task.set_result("finished")
    recancelled = [False]

    with caplog.at_level(logging.WARNING):
        result = await _await_guarded_cleanup(
            guarded_task,
            asyncio.current_task(),
            recancelled,
            logger,
        )

    assert result == "finished"
    assert recancelled == [False]


@pytest.mark.asyncio
async def test_guarded_cleanup_resolves_done_task_after_cancelled_shield(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    guarded_task: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    guarded_task.set_result("finished")
    recancelled = [False]

    async def cancelled_shield(awaitable: object) -> object:
        del awaitable
        raise asyncio.CancelledError

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.shield", cancelled_shield)

    with caplog.at_level(logging.WARNING):
        result = await _await_guarded_cleanup(
            guarded_task,
            asyncio.current_task(),
            recancelled,
            logger,
        )

    assert result == "finished"
    assert recancelled == [False]
    assert "Bounded stream cleanup was cancelled" in caplog.text


@pytest.mark.asyncio
async def test_guarded_cleanup_suspends_owner_cancellation_until_guard_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    guarded_task: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    recancelled = [False]
    calls = 0

    async def cancelled_once(awaitable: asyncio.Future[str]) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise asyncio.CancelledError
        awaitable.set_result("finished")
        return awaitable.result()

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.shield", cancelled_once)

    result = await _await_guarded_cleanup(
        guarded_task,
        asyncio.current_task(),
        recancelled,
        logger,
    )

    assert result == "finished"
    assert recancelled == [True]
