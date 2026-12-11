"""Domain contract for tracking in-flight persisted chat streams and their stop outcome."""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision


class ChatStreamStopStatus(StrEnum):
    """Closed outcome vocabulary for a stop/finalize request against a persisted stream."""

    STOPPED_PERSISTED = "stopped-persisted"
    ALREADY_STOPPED = "already-stopped"


class ChatStreamStopResult(BaseModel):
    """Outcome of persisting an aborted stream's partial content, keyed by stream identity."""

    model_config = ConfigDict(frozen=True)

    session_id: SessionId
    assistant_message_id: MessageId
    status: ChatStreamStopStatus
    session_revision: SessionRevision
    persisted: bool


class ChatStreamRegistryInterface(Protocol):
    """Process-local coordination point between a stop request and its owning stream task.

    Implementations must let one HTTP request (stream start) register a stream and let a
    different HTTP request (stop) cancel it and await the same persisted outcome, without
    the two requests sharing an asyncio task tree.

    Every registered stream's completion must become observable in finite time through
    exactly one of resolve_stopped / resolve_failed / resolve_naturally_completed / release
    (before it ever resolved), regardless of which path (stop success, stop failure,
    natural completion, provider failure, client disconnect) the stream task takes. A
    registered entry whose completion is never resolved leaves any concurrent
    request_stop() waiting forever.
    """

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        """Register a newly started stream so it becomes stoppable."""
        ...

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        """Block until a stop has been requested for this stream.

        The stream task must race this against its next unit of work (e.g. awaiting the
        next provider chunk) so a stop request is observed even while the provider itself
        is not producing output, not only between already-received chunks.
        """
        ...

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        """Cancel the in-flight stream and await its persisted stop outcome.

        A repeated call for a stream that already resolved returns the same outcome with
        status downgraded to ALREADY_STOPPED so callers can distinguish the request that
        performed the persist from later idempotent retries.

        Raises:
            AppException: with ChatErrorCode.STREAM_NOT_FOUND when no in-flight or recently
                completed stream matches, or ChatErrorCode.STREAM_STOP_FAILED when the stream
                was cancelled but persistence failed, timed out, or completed naturally
                before the stop request could take effect.
        """
        ...

    def resolve_stopped(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        result: ChatStreamStopResult,
    ) -> None:
        """Record that a stream reached a stop-persisted outcome, for stop-request awaiters."""
        ...

    def resolve_failed(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        error: BaseException,
    ) -> None:
        """Record that a stream's stop persistence failed, for stop-request awaiters."""
        ...

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        """Record that a stream finished on its own, for any concurrent stop-request awaiter.

        Must be called on every natural-completion path (success or provider failure) so a
        request_stop() that raced with completion does not wait forever. A no-op if the
        stream was never registered, was already released, or already resolved (e.g. a
        stop request won the race and persisted the partial first).
        """
        ...

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        """Remove the entry once the stream finished without ever being stopped."""
        ...
