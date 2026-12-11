"""Bounded cleanup helpers for provider-owned stream resources."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.infrastructure.async_task_observer import ensure_observed_future, retrieve_future_exception
from filomesa.infrastructure.config.provider_defaults import PROVIDER_STREAM_CLOSE_TIMEOUT_SECONDS


async def close_provider_stream(
    stream: object,
    *,
    logger: logging.Logger,
    provider_name: str,
    timeout_seconds: DurationSeconds = PROVIDER_STREAM_CLOSE_TIMEOUT_SECONDS,
) -> None:
    """Close an upstream stream with bounded cancellation-safe acknowledgement."""
    close_call = _resolve_close_call(stream)
    if close_call is None:
        return
    try:
        close_awaitable = _call_close(close_call)
    except Exception:
        logger.warning("Bounded provider stream close failed before acknowledgement", exc_info=True)
        return
    if close_awaitable is None:
        return
    await _shield_with_timeout(
        close_awaitable,
        logger=logger,
        timeout_seconds=timeout_seconds,
        timeout_message="%s provider stream close timed out after %ss",
        timeout_args=(provider_name, timeout_seconds),
    )


def _resolve_close_call(stream: object) -> Callable[[], object] | None:
    close = getattr(stream, "aclose", None)
    if callable(close):
        return close
    close = getattr(stream, "close", None)
    if callable(close):
        return close
    return None


def _call_close(close_call: Callable[[], object]) -> Awaitable[object] | None:
    result = close_call()
    if inspect.isawaitable(result):
        return result
    return None


async def _shield_with_timeout(
    awaitable: Awaitable[Any],
    *,
    logger: logging.Logger,
    timeout_seconds: DurationSeconds,
    timeout_message: str,
    timeout_args: tuple[object, ...],
) -> None:
    owner = asyncio.current_task()
    entry_cancellation_count = _suspend_cancellation(owner)
    guarded_task = ensure_observed_future(awaitable)
    deadline = asyncio.get_running_loop().time() + float(timeout_seconds)
    recancelled = [False]
    try:
        timed_out = await _await_guarded_cleanup(guarded_task, deadline, owner, recancelled, logger)
        if timed_out:
            guarded_task.cancel()
            logger.warning(timeout_message, *timeout_args)
    except Exception:
        logger.warning("Bounded provider stream close failed", exc_info=True)
    finally:
        _restore_cancellation(owner, entry_cancellation_count, recancelled[0])


def _suspend_cancellation(owner: asyncio.Task[object] | None) -> int:
    cancellation_count = owner.cancelling() if owner is not None else 0
    if owner is not None:
        for _ in range(cancellation_count):
            owner.uncancel()
    return cancellation_count


async def _await_guarded_cleanup(
    guarded_task: asyncio.Future[object],
    deadline: float,
    owner: asyncio.Task[object] | None,
    recancelled: list[bool],
    logger: logging.Logger,
) -> bool:
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            return True
        try:
            await asyncio.wait_for(asyncio.shield(guarded_task), timeout=remaining)
            return False
        except TimeoutError:
            return True
        except asyncio.CancelledError:
            if guarded_task.done():
                retrieve_future_exception(guarded_task)
                logger.warning("Bounded provider stream close was cancelled")
                return False
            recancelled[0] = True
            if owner is not None:
                owner.uncancel()


def _restore_cancellation(
    owner: asyncio.Task[object] | None,
    entry_cancellation_count: int,
    recancelled: bool,
) -> None:
    if owner is None:
        return
    while owner.cancelling():
        owner.uncancel()
    for _ in range(max(entry_cancellation_count, int(recancelled))):
        owner.cancel()
