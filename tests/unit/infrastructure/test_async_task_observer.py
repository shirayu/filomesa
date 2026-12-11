"""Tests for the infrastructure async task ownership boundary."""

import asyncio
import gc

import pytest

from filomesa.infrastructure.async_task_observer import await_observed_future, ensure_observed_future


@pytest.mark.asyncio
async def test_observed_future_retrieves_unawaited_failure() -> None:
    loop = asyncio.get_running_loop()
    captured: list[dict[str, object]] = []
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: captured.append(context))
    try:

        async def fail() -> None:
            raise RuntimeError("background failure")

        future = ensure_observed_future(fail())
        await asyncio.sleep(0)
        assert future.done()
        del future
        gc.collect()
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(previous_handler)

    assert captured == []


@pytest.mark.asyncio
async def test_observed_future_still_propagates_failure_to_later_awaiter() -> None:
    async def fail() -> None:
        raise RuntimeError("background failure")

    future = ensure_observed_future(fail())
    with pytest.raises(RuntimeError, match="background failure"):
        await future


@pytest.mark.asyncio
async def test_await_observed_future_does_not_cancel_source() -> None:
    release = asyncio.Event()

    async def wait_forever() -> str:
        await release.wait()
        return "done"

    source = ensure_observed_future(wait_forever())
    waiter = asyncio.create_task(await_observed_future(source))
    await asyncio.sleep(0)
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter

    assert not source.cancelled()
    release.set()
    assert await source == "done"


@pytest.mark.asyncio
async def test_await_observed_future_ignores_source_cancellation_after_result_done() -> None:
    loop = asyncio.get_running_loop()
    source: asyncio.Future[str] = loop.create_future()

    waiter = asyncio.create_task(await_observed_future(source))
    await asyncio.sleep(0)
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter

    # The internal result future is already done (cancelled) from the caller's
    # perspective above. Cancelling the source afterwards must not raise even
    # though the transfer callback's result-future is already resolved.
    source.cancel()
    await asyncio.sleep(0)
