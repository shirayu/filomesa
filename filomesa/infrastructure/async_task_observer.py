"""Shared ownership boundary for infrastructure asyncio tasks."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable


def ensure_observed_future[T](awaitable: Awaitable[T]) -> asyncio.Future[T]:
    """Schedule an awaitable and retrieve terminal exceptions even without a waiter.

    Awaiting the returned future still propagates its result or exception. The done
    callback only marks an exception as retrieved for the fire-and-forget or cancelled
    waiter case, preventing asyncio's unretrieved-exception warning.
    """
    future = asyncio.ensure_future(awaitable)
    return observe_future_exception(future)


def observe_future_exception[T](future: asyncio.Future[T]) -> asyncio.Future[T]:
    """Mark a future's terminal exception as retrieved without consuming it."""
    future.add_done_callback(retrieve_future_exception)
    return future


async def await_observed_future[T](future: asyncio.Future[T]) -> T:
    """Await a future without letting caller cancellation cancel the source or shield it."""
    result = observe_future_exception(asyncio.get_running_loop().create_future())

    def transfer(source: asyncio.Future[T]) -> None:
        if source.cancelled():
            if not result.done():
                result.cancel()
            return
        exception = source.exception()
        if exception is not None:
            if not result.done():
                result.set_exception(exception)
            return
        if not result.done():
            result.set_result(source.result())

    future.add_done_callback(transfer)
    return await result


def retrieve_future_exception[T](future: asyncio.Future[T]) -> None:
    if not future.cancelled():
        future.exception()
