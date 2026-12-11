"""Additional focused coverage split from the sibling contract test module."""

import asyncio
import logging

import pytest

from filomesa.domain.value_objects.durable_runtime_contract import CleanupOutcomeStatus
from filomesa.usecase.chat.stream_persistence import (
    _await_guarded_cleanup,
    _resolve_finished_guarded_task,
    _restore_cancellation,
    _suspend_cancellation,
)
from tests.unit.usecase.chat.test_stream_persistence_cleanup import _make_supervisor, _run_cleanup, logger


@pytest.mark.asyncio
async def test_guarded_cleanup_handles_synthetic_cancellation_without_owner(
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
        None,
        recancelled,
        logger,
    )

    assert result == "finished"
    assert recancelled == [True]


@pytest.mark.asyncio
async def test_finished_guarded_task_resolution_handles_cancelled_exception_and_result() -> None:
    cancelled: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    cancelled.cancel()
    assert _resolve_finished_guarded_task(cancelled) is None

    failed: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    failed.set_exception(RuntimeError("cleanup failed"))
    with pytest.raises(RuntimeError, match="cleanup failed"):
        _resolve_finished_guarded_task(failed)

    completed: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    completed.set_result("done")
    assert _resolve_finished_guarded_task(completed) == "done"


def test_restore_cancellation_is_noop_without_owner() -> None:
    assert _restore_cancellation(None, 1, recancelled=True) is None


def test_suspend_cancellation_is_noop_without_owner() -> None:
    assert _suspend_cancellation(None) == 0


@pytest.mark.asyncio
async def test_restore_cancellation_drains_current_owner_cancellation() -> None:
    owner = asyncio.current_task()
    assert owner is not None
    try:
        owner.cancel()
        assert owner.cancelling() > 0
        _restore_cancellation(owner, 0, recancelled=False)
        assert owner.cancelling() == 0
    finally:
        while owner.cancelling():
            owner.uncancel()


@pytest.mark.asyncio
async def test_run_cleanup_converts_guarded_cancellation_to_failure(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def raise_cancelled(
        guarded_task: asyncio.Future[object],
        owner: asyncio.Task[object] | None,
        recancelled: list[bool],
        logger: logging.Logger,
    ) -> object:
        del guarded_task, owner, recancelled, logger
        raise asyncio.CancelledError

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence._await_guarded_cleanup", raise_cancelled)

    with caplog.at_level(logging.WARNING):
        outcome = await _run_cleanup(asyncio.sleep(0, result="done"))

    assert outcome.status == CleanupOutcomeStatus.FAILURE
    assert "Bounded stream cleanup was cancelled" in caplog.text


@pytest.mark.asyncio
async def test_resource_fatal_not_emitted_on_complete_status_with_outstanding_resources() -> None:
    """stream.resource-fatal is scoped to timeout only, not complete/failure statuses."""
    supervisor = _make_supervisor()

    outcome = await _run_cleanup(
        asyncio.sleep(0, result="done"),
        resource_count=3,
        supervisor=supervisor,
        fatal_cause="original-failure-identity",
    )

    assert outcome.status == CleanupOutcomeStatus.COMPLETE
    supervisor.emit_runtime_resource_fatal.assert_not_called()


@pytest.mark.asyncio
async def test_resource_fatal_not_emitted_on_failure_status_with_outstanding_resources() -> None:
    """stream.resource-fatal is scoped to timeout only, not complete/failure statuses."""
    supervisor = _make_supervisor()

    async def failing() -> None:
        raise RuntimeError("boom")

    outcome = await _run_cleanup(
        failing(),
        resource_count=3,
        supervisor=supervisor,
        fatal_cause="original-failure-identity",
    )

    assert outcome.status == CleanupOutcomeStatus.FAILURE
    supervisor.emit_runtime_resource_fatal.assert_not_called()
