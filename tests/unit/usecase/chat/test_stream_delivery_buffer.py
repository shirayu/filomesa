"""Capacity contracts for typed detached stream delivery."""

from __future__ import annotations

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent
from filomesa.usecase.chat.send_chat_message_streaming_detached import _StreamDeliveryBuffer


@pytest.mark.asyncio
async def test_delivery_buffer_enforces_frame_and_utf8_byte_limits() -> None:
    buffer = _StreamDeliveryBuffer(max_queued_frames=2, max_queued_payload_bytes=392)
    first = ProviderChunkEvent(id="ab")
    second = ProviderChunkEvent(id="🙂")

    assert await buffer.offer(first) is True
    assert await buffer.offer(second) is True
    assert buffer.queued_frame_count == 2
    assert buffer.queued_payload_bytes == 392
    assert await buffer.offer(ProviderChunkEvent(id="x")) is False
    assert buffer.queued_frame_count == 2
    assert buffer.queued_payload_bytes == 392

    assert await buffer.next_item() == first
    assert await buffer.next_item() == second
    with pytest.raises(AppException):
        await buffer.next_item()


@pytest.mark.parametrize(
    ("max_queued_frames", "max_queued_payload_bytes"),
    [(0, 1), (1, 0)],
)
def test_delivery_buffer_rejects_non_positive_limits(
    max_queued_frames: int,
    max_queued_payload_bytes: int,
) -> None:
    with pytest.raises(AppException, match="limits must be positive"):
        _StreamDeliveryBuffer(
            max_queued_frames=max_queued_frames,
            max_queued_payload_bytes=max_queued_payload_bytes,
        )


@pytest.mark.asyncio
async def test_delivery_buffer_rejects_frame_count_above_limit() -> None:
    buffer = _StreamDeliveryBuffer(max_queued_frames=2, max_queued_payload_bytes=1024)

    assert await buffer.offer(ProviderChunkEvent(id="a")) is True
    assert await buffer.offer(ProviderChunkEvent(id="b")) is True
    assert await buffer.offer(ProviderChunkEvent(id="c")) is False


@pytest.mark.asyncio
async def test_delivery_buffer_rejects_utf8_bytes_above_limit() -> None:
    buffer = _StreamDeliveryBuffer(max_queued_frames=3, max_queued_payload_bytes=394)

    assert await buffer.offer(ProviderChunkEvent(id="1234")) is True
    assert await buffer.offer(ProviderChunkEvent(id="🙂")) is True
    assert buffer.queued_payload_bytes == 394
    assert await buffer.offer(ProviderChunkEvent(id="x")) is False
    assert buffer.queued_frame_count == 2
    assert buffer.queued_payload_bytes == 394


@pytest.mark.asyncio
async def test_delivery_buffer_rejects_one_oversized_multibyte_frame() -> None:
    buffer = _StreamDeliveryBuffer(max_queued_frames=2, max_queued_payload_bytes=200)

    assert await buffer.offer(ProviderChunkEvent(id="🙂🙂")) is False
    assert buffer.queued_frame_count == 0
    assert buffer.queued_payload_bytes == 0
    with pytest.raises(AppException):
        await buffer.next_item()


@pytest.mark.asyncio
async def test_delivery_buffer_terminal_state_does_not_need_queue_capacity() -> None:
    buffer = _StreamDeliveryBuffer(max_queued_frames=1, max_queued_payload_bytes=201)
    accepted = ProviderChunkEvent(id="accepted")
    assert await buffer.offer(accepted) is True

    await buffer.finish()

    assert await buffer.next_item() == accepted
    assert await buffer.next_item() is None
