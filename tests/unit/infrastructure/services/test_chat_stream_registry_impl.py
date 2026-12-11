"""Tests for InProcessChatStreamRegistry stop/finalize coordination contract."""

from __future__ import annotations

import asyncio
import gc
import uuid

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import ChatStreamStopResult, ChatStreamStopStatus
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry


def _ids() -> tuple[uuid.UUID, uuid.UUID]:
    return uuid.uuid4(), uuid.uuid4()


def _stopped_result(session_id: uuid.UUID, assistant_message_id: uuid.UUID, revision: int = 2) -> ChatStreamStopResult:
    return ChatStreamStopResult(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        status=ChatStreamStopStatus.STOPPED_PERSISTED,
        session_revision=revision,
        persisted=True,
    )


@pytest.mark.asyncio
async def test_request_stop_for_unregistered_stream_raises_not_found() -> None:
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()

    with pytest.raises(AppException) as exc_info:
        await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)

    assert exc_info.value.error_code == ChatErrorCode.STREAM_NOT_FOUND


@pytest.mark.asyncio
async def test_request_stop_waits_for_commit_before_returning() -> None:
    """The stop request must not return until the stream task resolves the outcome."""
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    observed: list[str] = []

    async def persist_then_resolve() -> None:
        await registry.wait_for_cancel_requested(session_id=session_id, assistant_message_id=assistant_message_id)
        observed.append("persist_started")
        observed.append("persist_completed")
        registry.resolve_stopped(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            result=_stopped_result(session_id, assistant_message_id),
        )

    stream_task = asyncio.create_task(persist_then_resolve())
    result = await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    await stream_task

    assert observed == ["persist_started", "persist_completed"]
    assert result.status == ChatStreamStopStatus.STOPPED_PERSISTED
    assert result.session_revision == 2
    assert result.persisted is True


@pytest.mark.asyncio
async def test_wait_for_cancel_requested_unblocks_once_stop_is_requested() -> None:
    """The stream task's wait must resolve as soon as request_stop() is called, even
    while the stream itself is not otherwise making progress (e.g. awaiting a stalled
    provider): this is the core fix for the race where Stop could wait forever."""
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    wait_task = asyncio.create_task(
        registry.wait_for_cancel_requested(session_id=session_id, assistant_message_id=assistant_message_id)
    )
    await asyncio.sleep(0)
    assert not wait_task.done()

    async def resolve_soon() -> None:
        await asyncio.sleep(0)
        registry.resolve_stopped(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            result=_stopped_result(session_id, assistant_message_id),
        )

    asyncio.create_task(resolve_soon())
    await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)

    await asyncio.wait_for(wait_task, timeout=1.0)


@pytest.mark.asyncio
async def test_repeated_request_stop_returns_already_stopped_without_recommitting() -> None:
    """A second Stop click (or client retry) must reuse the first outcome, not re-run
    persistence, and its status must be downgraded to already-stopped so the caller can
    tell the two requests apart."""
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    async def resolve_soon() -> None:
        await asyncio.sleep(0)
        registry.resolve_stopped(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            result=_stopped_result(session_id, assistant_message_id),
        )

    asyncio.create_task(resolve_soon())
    first = await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    second = await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)

    assert first.status == ChatStreamStopStatus.STOPPED_PERSISTED
    assert second.status == ChatStreamStopStatus.ALREADY_STOPPED
    assert second.session_revision == first.session_revision
    assert second.persisted == first.persisted


@pytest.mark.asyncio
async def test_request_stop_propagates_failure_without_leaving_partial_success() -> None:
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    async def resolve_failed_soon() -> None:
        await asyncio.sleep(0)
        registry.resolve_failed(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            error=TimeoutError("persist timed out"),
        )

    asyncio.create_task(resolve_failed_soon())

    with pytest.raises(AppException) as exc_info:
        await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert exc_info.value.error_code == ChatErrorCode.STREAM_STOP_FAILED

    # A retry after a failed outcome must observe the same failure, not resurrect success.
    with pytest.raises(AppException) as retry_exc_info:
        await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert retry_exc_info.value.error_code == ChatErrorCode.STREAM_STOP_FAILED


@pytest.mark.asyncio
async def test_natural_completion_racing_a_stop_request_resolves_it_as_failed() -> None:
    """If the stream finishes on its own just as a stop request arrives, the stop
    request must not hang forever: it must resolve (as a failure, since there is no
    persisted stop outcome to report) in finite time. This is the fix for the natural-
    completion race where release() used to just drop the entry and leave any
    concurrent request_stop() awaiting a future that would never resolve.
    """
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    async def complete_naturally_soon() -> None:
        await asyncio.sleep(0)
        registry.resolve_naturally_completed(session_id=session_id, assistant_message_id=assistant_message_id)

    asyncio.create_task(complete_naturally_soon())

    with pytest.raises(AppException) as exc_info:
        await asyncio.wait_for(
            registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id),
            timeout=1.0,
        )
    assert exc_info.value.error_code == ChatErrorCode.STREAM_STOP_FAILED


@pytest.mark.asyncio
async def test_natural_completion_without_stop_removes_entry_without_future_exception() -> None:
    """The overwhelming common case: a stream finishes on its own and nobody ever calls
    Stop. This must not set an exception on completion_future that nothing will ever
    retrieve (which asyncio reports as "Future exception was never retrieved" once the
    future is garbage-collected), and must not leave the entry sitting in the registry
    until the completed-result TTL expires.
    """
    loop = asyncio.get_running_loop()
    captured_exceptions: list[dict[str, object]] = []
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: captured_exceptions.append(context))
    try:
        registry = InProcessChatStreamRegistry()
        session_id, assistant_message_id = _ids()
        registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

        registry.resolve_naturally_completed(session_id=session_id, assistant_message_id=assistant_message_id)

        with pytest.raises(AppException) as exc_info:
            await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
        assert exc_info.value.error_code == ChatErrorCode.STREAM_NOT_FOUND

        # Force GC so an unretrieved exception on a dropped future would surface now.
        gc.collect()
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(previous_handler)

    # Check only for the specific leak this test guards against, not any exception
    # captured by the loop handler: an unrelated background task raising during this
    # window would otherwise make the test flaky for reasons unrelated to the registry.
    assert not any(context.get("message") == "Future exception was never retrieved" for context in captured_exceptions)

    assert captured_exceptions == []


@pytest.mark.asyncio
async def test_resolve_failed_without_stop_does_not_leak_an_unretrieved_future_exception() -> None:
    """The overwhelming common case for a provider failure: the stream fails on its own
    and nobody ever calls Stop. Unlike resolve_naturally_completed, resolve_failed keeps
    the entry (so a late/racing Stop can still observe the failure), which means the
    completion_future only becomes collectible once the whole registry is dropped -
    exactly what happens when a request's use case (and its registry) goes out of scope
    after the stream fails with no Stop waiter. That drop must not surface asyncio's
    "Future exception was never retrieved" warning.
    """
    loop = asyncio.get_running_loop()
    captured_exceptions: list[dict[str, object]] = []
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: captured_exceptions.append(context))
    try:
        registry: InProcessChatStreamRegistry | None = InProcessChatStreamRegistry()
        session_id, assistant_message_id = _ids()
        registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

        registry.resolve_failed(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            error=RuntimeError("provider failed"),
        )

        # Drop the only reference and force GC so an unretrieved exception on the
        # now-collectible future would surface now.
        registry = None
        gc.collect()
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(previous_handler)

    assert not any(context.get("message") == "Future exception was never retrieved" for context in captured_exceptions)
    assert captured_exceptions == []


@pytest.mark.asyncio
async def test_resolve_naturally_completed_is_a_noop_after_stop_already_resolved() -> None:
    """If a stop request wins the race and persists first, a later natural-completion
    signal from the stream task must not overwrite that outcome."""
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )
    registry.resolve_naturally_completed(session_id=session_id, assistant_message_id=assistant_message_id)

    result = await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert result.status == ChatStreamStopStatus.STOPPED_PERSISTED
    assert result.session_revision == 2


@pytest.mark.asyncio
async def test_register_rejects_duplicate_registration_while_unresolved() -> None:
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    with pytest.raises(AppException) as exc_info:
        registry.register(session_id=session_id, assistant_message_id=assistant_message_id)
    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_register_allowed_again_after_previous_entry_resolved() -> None:  # lint: allow-no-assert - no-raise
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)
    registry.resolve_naturally_completed(session_id=session_id, assistant_message_id=assistant_message_id)

    # Re-registering (e.g. the same assistant_message_id reused after full cleanup) must
    # not raise once the prior entry has resolved.
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)


@pytest.mark.asyncio
async def test_release_removes_unstopped_entry_but_not_a_completed_one() -> None:
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    registry.release(session_id=session_id, assistant_message_id=assistant_message_id)

    with pytest.raises(AppException) as exc_info:
        await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert exc_info.value.error_code == ChatErrorCode.STREAM_NOT_FOUND


@pytest.mark.asyncio
async def test_release_after_resolution_keeps_completed_result_available() -> None:
    """release() only clears streams that finished naturally; a stopped entry must stay
    available for late/duplicate stop requests until its TTL expires."""
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)
    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )

    registry.release(session_id=session_id, assistant_message_id=assistant_message_id)

    result = await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert result.session_revision == 2


@pytest.mark.asyncio
async def test_completed_result_expires_after_ttl() -> None:
    registry = InProcessChatStreamRegistry(completed_result_ttl_seconds=0.01)
    session_id, assistant_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)
    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )
    await asyncio.sleep(0.02)  # lint: allow-real-sleep - TTL expiry runs on the real monotonic clock

    # Registering a new stream anywhere prunes expired entries; simulate that by
    # registering an unrelated stream, then confirm the expired entry is gone.
    other_session_id, other_assistant_message_id = _ids()
    registry.register(session_id=other_session_id, assistant_message_id=other_assistant_message_id)

    with pytest.raises(AppException) as exc_info:
        await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert exc_info.value.error_code == ChatErrorCode.STREAM_NOT_FOUND


@pytest.mark.asyncio
async def test_distinct_streams_do_not_interfere() -> None:
    """A stop request for one assistant_message_id must not resolve or observe another's."""
    registry = InProcessChatStreamRegistry()
    session_id, first_message_id = _ids()
    _, second_message_id = _ids()
    registry.register(session_id=session_id, assistant_message_id=first_message_id)
    registry.register(session_id=session_id, assistant_message_id=second_message_id)

    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=first_message_id,
        result=_stopped_result(session_id, first_message_id),
    )

    second_wait_task = asyncio.create_task(
        registry.wait_for_cancel_requested(session_id=session_id, assistant_message_id=second_message_id)
    )
    await asyncio.sleep(0)
    assert not second_wait_task.done()
    second_wait_task.cancel()

    first_result = await registry.request_stop(session_id=session_id, assistant_message_id=first_message_id)
    assert first_result.assistant_message_id == first_message_id


@pytest.mark.asyncio
async def test_wait_for_cancel_requested_for_missing_entry_waits_until_caller_cancels() -> None:
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()

    wait_task = asyncio.create_task(
        registry.wait_for_cancel_requested(session_id=session_id, assistant_message_id=assistant_message_id)
    )
    await asyncio.sleep(0)
    assert not wait_task.done()

    wait_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await wait_task


@pytest.mark.asyncio
async def test_wait_for_cancel_requested_missing_entry_returns_if_placeholder_event_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import filomesa.infrastructure.services.chat_stream_registry_impl as registry_module

    class CompletingEvent:
        async def wait(self) -> None:
            return None

    monkeypatch.setattr(registry_module.asyncio, "Event", CompletingEvent)
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()
    assert registry_module._key(session_id, assistant_message_id) not in registry._entries

    await registry.wait_for_cancel_requested(session_id=session_id, assistant_message_id=assistant_message_id)

    assert registry_module._key(session_id, assistant_message_id) not in registry._entries


@pytest.mark.asyncio
async def test_resolve_helpers_are_noops_for_missing_or_already_completed_entries() -> None:
    registry = InProcessChatStreamRegistry()
    session_id, assistant_message_id = _ids()

    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )
    registry.resolve_failed(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        error=RuntimeError("missing"),
    )

    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)
    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )
    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id, revision=3),
    )
    registry.resolve_failed(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        error=RuntimeError("already-complete"),
    )

    result = await registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    assert result.session_revision == 2
