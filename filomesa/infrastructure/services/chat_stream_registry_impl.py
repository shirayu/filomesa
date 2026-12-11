"""Process-local in-memory implementation of ChatStreamRegistryInterface.

This registry only coordinates stream stop requests within a single process. It assumes
the server runs as a single uvicorn worker (see docs/frontend/architecture/chat/streaming.md
and docs/cross-cutting/multi-tab.md for the stop/finalize API contract this backs). If the
backend is ever deployed with multiple worker processes, this registry stops being a valid
coordination point and a shared store (e.g. Redis) would be required instead.
"""

from __future__ import annotations

import asyncio
import time

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import (
    ChatStreamRegistryInterface,
    ChatStreamStopResult,
    ChatStreamStopStatus,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.infrastructure.config.chat_stream_defaults import COMPLETED_CHAT_STREAM_RESULT_TTL_SECONDS


class _StreamNaturallyCompletedError(Exception):
    """Internal signal: the stream finished on its own before a stop request took effect."""


class _StreamEntry:
    """Runtime coordination handle for one in-flight stream.

    Not a Pydantic model: it holds live asyncio primitives (Event, Future), which are
    process-runtime objects, not serializable I/O-boundary data.
    """

    def __init__(self) -> None:
        self.cancel_event: asyncio.Event = asyncio.Event()
        self.completion_future: asyncio.Future[ChatStreamStopResult] = asyncio.get_running_loop().create_future()
        self.completed_at: float | None = None
        self.stop_requested: bool = False


def _key(session_id: SessionId, assistant_message_id: MessageId) -> tuple[SessionId, MessageId]:
    return (session_id, assistant_message_id)


class InProcessChatStreamRegistry(ChatStreamRegistryInterface):
    """Process-local registry keyed by (session_id, assistant_message_id)."""

    def __init__(self, *, completed_result_ttl_seconds: float = COMPLETED_CHAT_STREAM_RESULT_TTL_SECONDS) -> None:
        self._entries: dict[tuple[SessionId, MessageId], _StreamEntry] = {}
        self._completed_result_ttl_seconds = completed_result_ttl_seconds

    def _prune_expired_locked(self) -> None:
        now = time.monotonic()
        expired = [
            key
            for key, entry in self._entries.items()
            if entry.completed_at is not None and now - entry.completed_at > self._completed_result_ttl_seconds
        ]
        for key in expired:
            del self._entries[key]

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        self._prune_expired_locked()
        key = _key(session_id, assistant_message_id)
        existing = self._entries.get(key)
        if existing is not None and not existing.completion_future.done():
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                f"Stream already registered and unresolved for "
                f"session_id={session_id} assistant_message_id={assistant_message_id}",
            )
        self._entries[key] = _StreamEntry()

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        entry = self._entries.get(_key(session_id, assistant_message_id))
        if entry is None:
            # Nothing to wait on; the caller's own iteration governs progress.
            await asyncio.Event().wait()
            return
        await entry.cancel_event.wait()

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        key = _key(session_id, assistant_message_id)
        entry = self._entries.get(key)
        if entry is None:
            raise AppException(
                ChatErrorCode.STREAM_NOT_FOUND,
                f"No stream registered for assistant_message_id={assistant_message_id}",
            )

        is_first_request = not entry.stop_requested
        entry.stop_requested = True
        entry.cancel_event.set()

        try:
            result = await entry.completion_future
        except _StreamNaturallyCompletedError as error:
            raise AppException(
                ChatErrorCode.STREAM_STOP_FAILED,
                f"Stream for assistant_message_id={assistant_message_id} completed naturally "
                "before the stop request could take effect",
            ) from error
        except Exception as error:
            raise AppException(
                ChatErrorCode.STREAM_STOP_FAILED,
                f"Failed to persist stream partial for assistant_message_id={assistant_message_id}",
            ) from error

        if is_first_request:
            return result
        return result.model_copy(update={"status": ChatStreamStopStatus.ALREADY_STOPPED})

    def resolve_stopped(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        result: ChatStreamStopResult,
    ) -> None:
        entry = self._entries.get(_key(session_id, assistant_message_id))
        if entry is None or entry.completion_future.done():
            return
        entry.completion_future.set_result(result)
        entry.completed_at = time.monotonic()

    def resolve_failed(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        error: BaseException,
    ) -> None:
        entry = self._entries.get(_key(session_id, assistant_message_id))
        if entry is None or entry.completion_future.done():
            return
        entry.completion_future.set_exception(error)
        entry.completed_at = time.monotonic()
        # Unlike resolve_stopped's result, this exception has no guaranteed reader: the
        # overwhelmingly common case is a provider failure with no concurrent Stop
        # request, so entry (and this future) is dropped once the registry itself goes
        # out of scope. Reading it now marks it retrieved so that drop does not surface
        # asyncio's "Future exception was never retrieved" warning; a later request_stop()
        # still observes the same exception via `await`.
        entry.completion_future.exception()

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        key = _key(session_id, assistant_message_id)
        entry = self._entries.get(key)
        if entry is None or entry.completion_future.done():
            return

        if entry.stop_requested:
            # A concurrent request_stop() is (or was) awaiting this future; it must
            # observe a finite-time outcome instead of hanging forever.
            entry.completion_future.set_exception(_StreamNaturallyCompletedError())
            entry.completed_at = time.monotonic()
            return

        # No stop waiter exists for the common case of an unremarkable natural
        # completion. Setting an exception nobody will ever await would surface as an
        # "exception was never retrieved" warning on every ordinary stream; just drop
        # the entry instead of leaving it to expire via the completed-result TTL.
        del self._entries[key]

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        key = _key(session_id, assistant_message_id)
        entry = self._entries.get(key)
        if entry is None or entry.completed_at is not None:
            return
        del self._entries[key]
