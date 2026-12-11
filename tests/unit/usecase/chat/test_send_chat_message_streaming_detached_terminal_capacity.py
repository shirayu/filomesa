"""Terminal signaling remains independent of detached delivery capacity."""

import asyncio
import logging
import uuid
from typing import Any

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.usecase.chat import send_chat_message_streaming_detached
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat
from filomesa.usecase.chat.send_chat_message_streaming_detached import (
    _finish_producer,
    _handle_lifecycle_error,
    _handle_terminal_transport_error,
    _handle_unexpected_error,
    _StreamDeliveryBuffer,
)
from filomesa.usecase.chat.send_chat_message_streaming_finalize import StreamContext
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_lifecycle import HeartbeatFailedError
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.factories import make_session_revision, make_typed_double
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _context(*, heartbeat: DurableActionHeartbeat | None = None) -> StreamContext:
    return StreamContext(
        uow=StubUnitOfWork(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        parent_message_id=uuid.uuid4(),
        user_message_evidence=make_persisted_mutation_evidence(
            session_id=uuid.uuid4(),
            session_revision=make_session_revision(1),
            mutation_id=PersistedMutationId.SEND_USER_MESSAGE,
            caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
        ),
        abort_persist_timeout_seconds=5,
        logger=logging.getLogger(__name__),
        stream_registry=None,
        has_images=False,
        durable_action=None,
        heartbeat=heartbeat,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("terminal_kind", "expected_error"),
    [
        ("cancellation", asyncio.CancelledError),
        ("heartbeat", HeartbeatFailedError),
        ("persistence", AppException),
    ],
)
async def test_full_delivery_buffer_does_not_block_terminal_failure(
    terminal_kind: str,
    expected_error: type[BaseException],
) -> None:
    delivery = _StreamDeliveryBuffer(max_queued_frames=1, max_queued_payload_bytes=201)
    accepted = ProviderChunkEvent(id="accepted")
    assert await delivery.offer(accepted) is True
    ctx = _context()
    state = AssistantStreamState()

    if terminal_kind == "cancellation":
        terminal = _handle_terminal_transport_error(ctx, state, delivery, asyncio.CancelledError())
    elif terminal_kind == "heartbeat":
        terminal = _handle_lifecycle_error(ctx, delivery, HeartbeatFailedError())
    else:
        terminal = _handle_unexpected_error(
            ctx, delivery, AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "persist failed")
        )

    await asyncio.wait_for(terminal, timeout=1)
    assert await delivery.next_item() == accepted
    with pytest.raises(expected_error):
        await delivery.next_item()


@pytest.mark.asyncio
async def test_full_delivery_buffer_does_not_block_normal_producer_finish() -> None:
    delivery = _StreamDeliveryBuffer(max_queued_frames=1, max_queued_payload_bytes=201)
    accepted = ProviderChunkEvent(id="accepted")
    assert await delivery.offer(accepted) is True

    await asyncio.wait_for(_finish_producer(_context(), AssistantStreamState(), delivery), timeout=1)

    assert await delivery.next_item() == accepted
    assert await delivery.next_item() is None


@pytest.mark.asyncio
async def test_cleanup_failure_after_terminal_failure_is_logged_without_replacing_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def fail_to_stop() -> None:
        raise RuntimeError("heartbeat cleanup failed")

    ctx = _context(heartbeat=make_typed_double(DurableActionHeartbeat, stop=fail_to_stop))
    delivery = _StreamDeliveryBuffer()
    terminal_error = RuntimeError("provider failed")
    await delivery.finish(terminal_error)

    with caplog.at_level(logging.ERROR):
        await _finish_producer(ctx, AssistantStreamState(), delivery)

    assert delivery.terminal_error is terminal_error
    assert "Detached chat stream producer failed" in caplog.text


@pytest.mark.asyncio
async def test_full_delivery_buffer_does_not_block_durable_fallback_settlement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    action = DurableActionRecord.model_construct()
    ctx = _context()
    ctx.durable_action = action
    settlements: list[dict[str, Any]] = []
    delivery = _StreamDeliveryBuffer(max_queued_frames=1, max_queued_payload_bytes=201)
    assert await delivery.offer(ProviderChunkEvent(id="accepted")) is True

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    monkeypatch.setattr(send_chat_message_streaming_detached, "settle_claimed_action_fallback", settle)

    await asyncio.wait_for(
        _handle_unexpected_error(ctx, delivery, RuntimeError("provider failed")),
        timeout=1,
    )

    assert settlements[0]["action"] is action
    assert await delivery.next_item() == ProviderChunkEvent(id="accepted")
    with pytest.raises(RuntimeError, match="provider failed"):
        await delivery.next_item()
