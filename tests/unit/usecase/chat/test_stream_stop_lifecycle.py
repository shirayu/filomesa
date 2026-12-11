"""Unit tests for the shared provider-chunk-vs-stop-signal race.

next_chunk_or_stop is the one piece of the stop/finalize contract that both
send_chat_message_streaming.py and continuation_streaming.py delegate to.
These tests exercise it directly against a real InProcessChatStreamRegistry,
independent of either usecase, so a future third stream generator can rely on
the same coverage without re-deriving it.
"""

from __future__ import annotations

import asyncio
import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import (
    ChatStreamRegistryInterface,
    ChatStreamStopResult,
    ChatStreamStopStatus,
)
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.durable_runtime_contract import ProcessReadyEvent
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.usecase.chat.stream_stop_lifecycle import (
    HeartbeatFailedError,
    LeaseLostError,
    StopRequestedError,
    _select_result,
    next_chunk_or_stop,
    raise_runtime_failure,
)
from filomesa.usecase.chat.stream_stop_registration import (
    resolve_stream_stop_failed,
    resolve_stream_stop_persisted,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


async def _endless_iterator():
    """An async generator that never yields, simulating a stalled provider."""
    await asyncio.Event().wait()
    yield event_from_sse_fixture("unreachable")  # pragma: no cover


async def _single_chunk_iterator(chunk: ChatStreamEvent):
    yield chunk


async def _ready_chunk(chunk: ChatStreamEvent) -> ChatStreamEvent:
    return chunk


async def _ready_event(event: ProcessReadyEvent) -> ProcessReadyEvent:
    return event


def _stopped_result(session_id: uuid.UUID, assistant_message_id: uuid.UUID) -> ChatStreamStopResult:
    return ChatStreamStopResult(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        status=ChatStreamStopStatus.STOPPED_PERSISTED,
        session_revision=1,
        persisted=True,
    )


@pytest.mark.asyncio
async def test_returns_chunk_when_provider_wins_the_race() -> None:
    registry = InProcessChatStreamRegistry()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    expected = event_from_sse_fixture("hello")
    chunk = await next_chunk_or_stop(_single_chunk_iterator(expected), registry, session_id, assistant_message_id)

    assert chunk == expected


@pytest.mark.asyncio
async def test_raises_stop_requested_while_provider_is_stalled_indefinitely() -> None:
    """A stop request must win the race even if the provider never yields again.

    Regression: checking for a stop request only between already-received chunks
    made Stop hang forever against a stalled provider.
    """
    registry = InProcessChatStreamRegistry()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    next_chunk_task = asyncio.ensure_future(
        next_chunk_or_stop(_endless_iterator(), registry, session_id, assistant_message_id)
    )
    await asyncio.sleep(0)  # let next_chunk_or_stop start waiting on both tasks

    stop_task = asyncio.ensure_future(
        registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    )
    await asyncio.sleep(0)  # let request_stop set the cancel event

    with pytest.raises(StopRequestedError):
        await asyncio.wait_for(next_chunk_task, timeout=2.0)

    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )
    result = await stop_task
    assert result.status == ChatStreamStopStatus.STOPPED_PERSISTED


@pytest.mark.asyncio
async def test_no_pending_tasks_remain_after_stop_wins() -> None:
    """Both the chunk task and the cancel-wait task must be fully unwound.

    A leaked pending task would surface as an event-loop warning outside the test,
    a distinct failure mode from "Stop hangs forever" that the race's finally block
    exists specifically to prevent.
    """
    registry = InProcessChatStreamRegistry()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    tasks_before = {task for task in asyncio.all_tasks() if not task.done()}

    next_chunk_task = asyncio.ensure_future(
        next_chunk_or_stop(_endless_iterator(), registry, session_id, assistant_message_id)
    )
    await asyncio.sleep(0)
    stop_task = asyncio.ensure_future(
        registry.request_stop(session_id=session_id, assistant_message_id=assistant_message_id)
    )
    await asyncio.sleep(0)

    with pytest.raises(StopRequestedError):
        await asyncio.wait_for(next_chunk_task, timeout=2.0)

    registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=_stopped_result(session_id, assistant_message_id),
    )
    await stop_task

    tasks_after = {task for task in asyncio.all_tasks() if not task.done()} - tasks_before
    assert tasks_after == set()


@pytest.mark.asyncio
async def test_none_registry_returns_chunk_without_racing() -> None:
    """A None registry (no stop/finalize wiring, e.g. tests) is a plain passthrough."""
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()

    expected = event_from_sse_fixture("hello")
    chunk = await next_chunk_or_stop(_single_chunk_iterator(expected), None, session_id, assistant_message_id)

    assert chunk == expected


@pytest.mark.asyncio
async def test_durable_stop_has_priority_over_simultaneous_provider_chunk() -> None:
    async def durable_stop() -> ProcessReadyEvent:
        return ProcessReadyEvent.DURABLE_STOP

    with pytest.raises(StopRequestedError):
        await next_chunk_or_stop(
            _single_chunk_iterator(event_from_sse_fixture("late")),
            None,
            uuid.uuid4(),
            uuid.uuid4(),
            durable_stop,
        )


@pytest.mark.asyncio
async def test_wait_result_snapshot_does_not_hide_ready_higher_priority_source() -> None:
    chunk_task = asyncio.ensure_future(_ready_chunk(event_from_sse_fixture("late")))
    durable_task = asyncio.ensure_future(_ready_event(ProcessReadyEvent.DURABLE_STOP))
    await asyncio.sleep(0)

    with pytest.raises(StopRequestedError):
        _select_result(
            chunk_task=chunk_task,
            cancel_task=None,
            durable_task=durable_task,
        )


@pytest.mark.asyncio
async def test_lease_loss_aborts_a_stalled_provider() -> None:
    async def lease_loss() -> ProcessReadyEvent:
        return ProcessReadyEvent.LEASE_LOSS

    with pytest.raises(LeaseLostError):
        await next_chunk_or_stop(
            _endless_iterator(),
            None,
            uuid.uuid4(),
            uuid.uuid4(),
            lease_loss,
        )


def test_runtime_failure_mapping_preserves_contract_error_codes() -> None:
    with pytest.raises(AppException) as lease_exc:
        raise_runtime_failure(LeaseLostError())
    assert lease_exc.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT

    with pytest.raises(AppException) as heartbeat_exc:
        raise_runtime_failure(HeartbeatFailedError())
    assert heartbeat_exc.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_terminal_db_failure_ready_event_maps_to_heartbeat_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.usecase.chat.stream_stop_lifecycle as lifecycle

    chunk_task = asyncio.ensure_future(_ready_chunk(event_from_sse_fixture("late")))
    await asyncio.sleep(0)

    def fake_select_ready_event(*args: object, **kwargs: object) -> ProcessReadyEvent:
        return ProcessReadyEvent.TERMINAL_DB_FAILURE

    monkeypatch.setattr(lifecycle, "select_ready_event", fake_select_ready_event)
    with pytest.raises(HeartbeatFailedError):
        _select_result(
            chunk_task=chunk_task,
            cancel_task=None,
            durable_task=None,
        )


@pytest.mark.asyncio
async def test_stream_stop_registration_wrappers_are_null_safe_and_forward_registry_calls() -> None:
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    registry = InProcessChatStreamRegistry()
    registry.register(session_id=session_id, assistant_message_id=assistant_message_id)

    resolve_stream_stop_persisted(
        registry,
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        session_revision=2,
        persisted=True,
    )

    assert (
        resolve_stream_stop_persisted(
            None,
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            session_revision=2,
            persisted=True,
        )
        is None
    )
    assert (
        resolve_stream_stop_failed(
            None,
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            error=RuntimeError("failure"),
        )
        is None
    )

    recorder = MagicMock(spec=ChatStreamRegistryInterface)
    error = RuntimeError("failure")
    resolve_stream_stop_failed(
        recorder,
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        error=error,
    )
    recorder.resolve_failed.assert_called_once_with(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        error=error,
    )
