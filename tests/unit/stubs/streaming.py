"""Stalled async iterator stubs for streaming provider contract tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import TypeVar

T = TypeVar("T")


class StalledAsyncIterator(AsyncIterator[T]):
    """Yields a fixed prefix then hangs forever on the next read.

    Simulates a stalled upstream connection: the connection is alive but no
    more data arrives — the scenario that requires per-read timeouts.
    """

    def __init__(self, prefix: Sequence[T] = ()) -> None:
        self._prefix = list(prefix)
        self._index = 0
        self.closed = False
        self.close_started = asyncio.Event()
        self.close_released = asyncio.Event()
        self.delay_close = False

    def __aiter__(self) -> StalledAsyncIterator[T]:
        return self

    async def __anext__(self) -> T:
        if self._index < len(self._prefix):
            item = self._prefix[self._index]
            self._index += 1
            return item
        await asyncio.get_event_loop().create_future()
        raise AssertionError("unreachable")  # pragma: no cover

    async def aclose(self) -> None:
        self.close_started.set()
        if self.delay_close:
            await self.close_released.wait()
        self.closed = True
