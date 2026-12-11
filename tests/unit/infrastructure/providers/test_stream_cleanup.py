"""Provider stream cleanup contract tests."""

from __future__ import annotations

import asyncio
import gc
import logging

import pytest

from filomesa.infrastructure.providers.stream_cleanup import (
    _await_guarded_cleanup,
    _restore_cancellation,
    _suspend_cancellation,
    close_provider_stream,
)


class CancellationDelayingCloseStream:
    def __init__(self) -> None:
        self.close_started = asyncio.Event()
        self.close_cancelled = asyncio.Event()
        self.closed = False

    async def aclose(self) -> None:
        self.close_started.set()
        try:
            await asyncio.sleep(60.0)
        except asyncio.CancelledError:
            self.close_cancelled.set()
            await asyncio.sleep(0.2)
            self.closed = True


class RaisingCloseStream:
    def close(self) -> None:
        raise RuntimeError("close failed before awaitable")


class AsyncCloseStream:
    def __init__(self) -> None:
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


class SyncCloseStream:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class NoCloseStream:
    pass


class AsyncRaisingCloseStream:
    async def aclose(self) -> None:
        raise RuntimeError("close failed after acknowledgement")


@pytest.mark.asyncio
async def test_close_provider_stream_returns_on_deadline_when_close_swallows_cancellation() -> None:
    stream = CancellationDelayingCloseStream()
    loop = asyncio.get_running_loop()

    started_at = loop.time()
    await close_provider_stream(
        stream,
        logger=logging.getLogger(__name__),
        provider_name="Test",
        timeout_seconds=0.01,  # pyright: ignore[reportArgumentType] - fractional timeout exercises the deadline path
    )
    elapsed = loop.time() - started_at

    assert elapsed < 0.1  # lint: allow-wall-clock - deadline contract: close must return within the timeout
    await asyncio.wait_for(stream.close_cancelled.wait(), timeout=0.1)
    assert not stream.closed


@pytest.mark.asyncio
async def test_close_provider_stream_swallows_synchronous_close_failure(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        await close_provider_stream(
            RaisingCloseStream(),
            logger=logging.getLogger(__name__),
            provider_name="Test",
        )

    assert "Bounded provider stream close failed before acknowledgement" in caplog.text


@pytest.mark.asyncio
async def test_close_provider_stream_accepts_async_close_and_sync_close() -> None:
    asynchronous = AsyncCloseStream()
    synchronous = SyncCloseStream()

    await close_provider_stream(asynchronous, logger=logging.getLogger(__name__), provider_name="Test")
    await close_provider_stream(synchronous, logger=logging.getLogger(__name__), provider_name="Test")

    assert asynchronous.closed
    assert synchronous.closed


@pytest.mark.asyncio
async def test_close_provider_stream_accepts_missing_close_and_swallows_async_close_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    await close_provider_stream(NoCloseStream(), logger=logging.getLogger(__name__), provider_name="Test")

    with caplog.at_level(logging.WARNING):
        await close_provider_stream(AsyncRaisingCloseStream(), logger=logging.getLogger(__name__), provider_name="Test")

    assert "Bounded provider stream close failed" in caplog.text


@pytest.mark.asyncio
async def test_provider_cleanup_private_wait_reports_elapsed_deadline() -> None:
    recancelled = [False]
    pending: asyncio.Future[object] = asyncio.get_running_loop().create_future()

    timed_out = await _await_guarded_cleanup(
        pending,
        deadline=asyncio.get_running_loop().time() - 1,
        owner=None,
        recancelled=recancelled,
        logger=logging.getLogger(__name__),
    )

    assert timed_out is True


@pytest.mark.asyncio
async def test_provider_cleanup_private_wait_logs_when_cancelled_after_guarded_task_is_done(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recancelled = [False]
    done: asyncio.Future[object] = asyncio.get_running_loop().create_future()
    done.set_result(None)
    owner = asyncio.current_task()
    assert owner is not None

    async def cancelled_wait(awaitable: object, *, timeout: float) -> object:
        del awaitable, timeout
        raise asyncio.CancelledError

    monkeypatch.setattr("filomesa.infrastructure.providers.stream_cleanup.asyncio.wait_for", cancelled_wait)

    with caplog.at_level(logging.WARNING):
        timed_out = await _await_guarded_cleanup(
            done,
            deadline=asyncio.get_running_loop().time() + 1,
            owner=owner,
            recancelled=recancelled,
            logger=logging.getLogger(__name__),
        )

    assert timed_out is False
    assert recancelled == [False]
    assert "Bounded provider stream close was cancelled" in caplog.text


@pytest.mark.asyncio
async def test_provider_cleanup_retrieves_failure_when_cancelled_after_guarded_task_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancellation must not leave a failed provider-close task unobserved."""
    loop = asyncio.get_running_loop()
    captured: list[dict[str, object]] = []
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: captured.append(context))

    async def cancelled_wait(awaitable: object, *, timeout: float) -> object:
        del awaitable, timeout
        raise asyncio.CancelledError

    failed: asyncio.Future[object] = asyncio.get_running_loop().create_future()
    failed.set_exception(RuntimeError("close failed"))

    monkeypatch.setattr("filomesa.infrastructure.providers.stream_cleanup.asyncio.wait_for", cancelled_wait)
    try:
        timed_out = await _await_guarded_cleanup(
            failed,
            deadline=loop.time() + 1,
            owner=None,
            recancelled=[False],
            logger=logging.getLogger(__name__),
        )
        assert timed_out is False
        del failed
        gc.collect()
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(previous_handler)

    assert captured == []


@pytest.mark.asyncio
async def test_provider_cleanup_private_wait_suspends_owner_cancellation_until_deadline() -> None:
    recancelled = [False]
    pending: asyncio.Future[object] = asyncio.get_running_loop().create_future()
    owner = asyncio.current_task()
    assert owner is not None
    loop = asyncio.get_running_loop()

    loop.call_soon(owner.cancel)
    timed_out = await _await_guarded_cleanup(
        pending,
        deadline=loop.time() + 0.01,
        owner=owner,
        recancelled=recancelled,
        logger=logging.getLogger(__name__),
    )

    assert timed_out is True
    assert recancelled == [True]


@pytest.mark.asyncio
async def test_provider_cleanup_private_wait_uncancels_owner_after_synthetic_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recancelled = [False]
    pending: asyncio.Future[object] = asyncio.get_running_loop().create_future()
    owner = asyncio.current_task()
    assert owner is not None
    calls = 0

    async def cancelled_then_timeout(awaitable: object, *, timeout: float) -> object:
        nonlocal calls
        del awaitable, timeout
        calls += 1
        if calls == 1:
            owner.cancel()
            raise asyncio.CancelledError
        raise TimeoutError

    monkeypatch.setattr("filomesa.infrastructure.providers.stream_cleanup.asyncio.wait_for", cancelled_then_timeout)

    timed_out = await _await_guarded_cleanup(
        pending,
        deadline=asyncio.get_running_loop().time() + 1,
        owner=owner,
        recancelled=recancelled,
        logger=logging.getLogger(__name__),
    )

    assert timed_out is True
    assert recancelled == [True]
    assert owner.cancelling() == 0


@pytest.mark.asyncio
async def test_provider_cleanup_private_wait_retries_synthetic_cancellation_without_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recancelled = [False]
    pending: asyncio.Future[object] = asyncio.get_running_loop().create_future()
    calls = 0

    async def cancelled_then_timeout(awaitable: object, *, timeout: float) -> object:
        nonlocal calls
        del awaitable, timeout
        calls += 1
        if calls == 1:
            raise asyncio.CancelledError
        raise TimeoutError

    monkeypatch.setattr("filomesa.infrastructure.providers.stream_cleanup.asyncio.wait_for", cancelled_then_timeout)

    timed_out = await _await_guarded_cleanup(
        pending,
        deadline=asyncio.get_running_loop().time() + 1,
        owner=None,
        recancelled=recancelled,
        logger=logging.getLogger(__name__),
    )

    assert timed_out is True
    assert recancelled == [True]


def test_provider_cleanup_restore_is_noop_without_owner() -> None:
    assert _restore_cancellation(None, 1, recancelled=True) is None


def test_provider_cleanup_suspend_is_noop_without_owner() -> None:
    assert _suspend_cancellation(None) == 0


@pytest.mark.asyncio
async def test_provider_cleanup_restore_drains_existing_cancellation_without_recancelling() -> None:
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
