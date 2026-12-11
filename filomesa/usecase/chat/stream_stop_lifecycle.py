"""Shared stop-detection primitive for any stream-backed persisted chat action.

Every stream generator that wants to honor Stop (send, continuation, ...) must race the
provider's next chunk against a stop request rather than only checking for one between
already-received chunks; otherwise a provider that stalls mid-stream defeats Stop
entirely. This module owns that race so each usecase's stream generator does not
have to reimplement it.

register()/resolve_*() calls stay in stream_stop_registration.py's null-safe wrappers,
which callers use directly; this module only owns the chunk-vs-stop race itself.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.durable_runtime_contract import ProcessReadyEvent, ProcessState
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.usecase.chat.durable_stream_process import select_ready_event


class StopRequestedError(Exception):
    """Internal signal: a stop/finalize API request asked this stream to end."""


class LeaseLostError(Exception):
    """Internal signal: this process no longer owns the durable action fence."""


class HeartbeatFailedError(Exception):
    """Internal signal: durable lease observation failed."""


def raise_runtime_failure(error: LeaseLostError | HeartbeatFailedError) -> None:
    """Shared send/continuation mapping from an internal heartbeat signal to AppException."""
    if isinstance(error, LeaseLostError):
        raise AppException(
            ChatErrorCode.SESSION_REVISION_CONFLICT,
            "Durable action lease ownership was lost",
        ) from error
    raise AppException(
        ServerErrorCode.INTERNAL_ERROR,
        "Durable action heartbeat failed",
    ) from error


def _wait_tasks(
    *,
    chunk_task: asyncio.Task[ChatStreamEvent],
    stream_registry: ChatStreamRegistryInterface | None,
    session_id: SessionId,
    assistant_message_id: MessageId,
    durable_signal_waiter: Callable[[], Awaitable[ProcessReadyEvent]] | None,
) -> tuple[set[asyncio.Task[Any]], asyncio.Task[None] | None, asyncio.Task[ProcessReadyEvent] | None]:
    cancel_task = (
        asyncio.ensure_future(
            stream_registry.wait_for_cancel_requested(session_id=session_id, assistant_message_id=assistant_message_id)
        )
        if stream_registry is not None
        else None
    )
    durable_task = asyncio.ensure_future(durable_signal_waiter()) if durable_signal_waiter is not None else None
    tasks: set[asyncio.Task[Any]] = {task for task in (chunk_task, cancel_task, durable_task) if task is not None}
    return tasks, cancel_task, durable_task


def _select_result(
    *,
    chunk_task: asyncio.Task[ChatStreamEvent],
    cancel_task: asyncio.Task[None] | None,
    durable_task: asyncio.Task[ProcessReadyEvent] | None,
) -> ChatStreamEvent:
    ready_events: set[ProcessReadyEvent] = set()
    if durable_task is not None and durable_task.done():
        ready_events.add(durable_task.result())
    if cancel_task is not None and cancel_task.done():
        ready_events.add(ProcessReadyEvent.DURABLE_STOP)
    if chunk_task.done():
        ready_events.add(ProcessReadyEvent.PROVIDER_CHUNK)
    selected = select_ready_event(ProcessState.PROVIDER_RUNNING, ready_events)
    if selected == ProcessReadyEvent.LEASE_LOSS:
        raise LeaseLostError
    if selected == ProcessReadyEvent.TERMINAL_DB_FAILURE:
        raise HeartbeatFailedError
    if selected == ProcessReadyEvent.DURABLE_STOP:
        raise StopRequestedError
    return chunk_task.result()


async def next_chunk_or_stop(
    iterator: AsyncGenerator[ChatStreamEvent],
    stream_registry: ChatStreamRegistryInterface | None,
    session_id: SessionId,
    assistant_message_id: MessageId,
    durable_signal_waiter: Callable[[], Awaitable[ProcessReadyEvent]] | None = None,
) -> ChatStreamEvent:
    """Return the next provider chunk, or raise StopRequestedError if a stop wins first.

    Races the provider's next chunk against the stop signal so a stop is observed even
    while the provider itself is not producing output (the original implementation only
    checked for a stop request between already-received chunks, so a provider that
    stalled made Stop wait forever).
    """
    chunk_task = asyncio.ensure_future(anext(iterator))
    if stream_registry is None and durable_signal_waiter is None:
        return await chunk_task

    tasks, cancel_task, durable_task = _wait_tasks(
        chunk_task=chunk_task,
        stream_registry=stream_registry,
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        durable_signal_waiter=durable_signal_waiter,
    )
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        return _select_result(
            chunk_task=chunk_task,
            cancel_task=cancel_task,
            durable_task=durable_task,
        )
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        # Await both tasks so the loser is fully unwound (its cancellation processed,
        # any exception retrieved) before this function returns, rather than leaving a
        # pending task for the event loop to warn about later.
        await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )
