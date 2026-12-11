"""Tests for bounded audio metadata sanitization."""

from __future__ import annotations

import asyncio
import io
import threading
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import AudioProperties
from filomesa.infrastructure.media import audio_sanitizer as audio_sanitizer_module
from filomesa.infrastructure.media.audio_sanitizer import AudioSanitizer


@pytest.mark.asyncio
async def test_sanitizes_on_executor_without_blocking_event_loop() -> None:
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_sanitize(content_type: str, raw_data: bytes) -> tuple[bytes, str, str, None]:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=5)
        return raw_data, content_type, "wav", None

    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0)
    with patch.object(AudioSanitizer, "_sanitize_sync", staticmethod(blocking_sanitize)):
        task = asyncio.create_task(sanitizer.sanitize("audio/wav", b"audio"))
        try:
            await asyncio.wait_for(worker_entered.wait(), timeout=1)
            await asyncio.sleep(0)
            assert not task.done()
        finally:
            block_event.set()
            await task
            sanitizer.close()


@pytest.mark.asyncio
async def test_rejects_when_executor_capacity_is_full() -> None:
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_sanitize(content_type: str, raw_data: bytes) -> tuple[bytes, str, str, None]:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=5)
        return raw_data, content_type, "wav", None

    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0, acquire_timeout=0.05)
    with patch.object(AudioSanitizer, "_sanitize_sync", staticmethod(blocking_sanitize)):
        task = asyncio.create_task(sanitizer.sanitize("audio/wav", b"audio"))
        await asyncio.wait_for(worker_entered.wait(), timeout=1)
        try:
            with pytest.raises(AppException) as exc_info:
                await sanitizer.sanitize("audio/wav", b"second")
            assert exc_info.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
        finally:
            block_event.set()
            await task
            sanitizer.close()


@pytest.mark.asyncio
async def test_timeout_keeps_slot_until_executor_future_finishes() -> None:
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()
    calls = 0

    def blocking_sanitize(content_type: str, raw_data: bytes) -> tuple[bytes, str, str, None]:
        nonlocal calls
        calls += 1
        if calls == 1:
            loop.call_soon_threadsafe(worker_entered.set)
            block_event.wait(timeout=5)
        return raw_data, content_type, "wav", None

    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0, acquire_timeout=0.05, transform_timeout=0.05)
    with patch.object(AudioSanitizer, "_sanitize_sync", staticmethod(blocking_sanitize)):
        try:
            first = asyncio.create_task(sanitizer.sanitize("audio/wav", b"first"))
            await asyncio.wait_for(worker_entered.wait(), timeout=1)
            with pytest.raises(AppException) as timeout_error:
                await first
            assert timeout_error.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY

            with pytest.raises(AppException) as busy_error:
                await sanitizer.sanitize("audio/wav", b"second")
            assert busy_error.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY

            block_event.set()
            await asyncio.sleep(0)
            await asyncio.wait_for(sanitizer.sanitize("audio/wav", b"third"), timeout=1)
        finally:
            block_event.set()
            sanitizer.close()


@pytest.mark.asyncio
async def test_cancellation_keeps_slot_until_executor_future_finishes() -> None:
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_sanitize(content_type: str, raw_data: bytes) -> tuple[bytes, str, str, None]:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=5)
        return raw_data, content_type, "wav", None

    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0, acquire_timeout=0.05)
    with patch.object(AudioSanitizer, "_sanitize_sync", staticmethod(blocking_sanitize)):
        task = asyncio.create_task(sanitizer.sanitize("audio/wav", b"audio"))
        await asyncio.wait_for(worker_entered.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        try:
            with pytest.raises(AppException) as exc_info:
                await sanitizer.sanitize("audio/wav", b"second")
            assert exc_info.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
        finally:
            block_event.set()
            await asyncio.wait_for(sanitizer.sanitize("audio/wav", b"third"), timeout=1)
            sanitizer.close()


@pytest.mark.asyncio
async def test_rejects_new_work_after_close() -> None:
    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0)
    sanitizer.close()

    with pytest.raises(AppException) as exc_info:
        await sanitizer.sanitize("audio/wav", b"audio")

    assert exc_info.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY


@pytest.mark.asyncio
async def test_rejects_waiting_work_when_closed_before_executor_admission() -> None:
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    def blocking_sanitize(content_type: str, raw_data: bytes) -> tuple[bytes, str, str, None]:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=5)
        return raw_data, content_type, "wav", None

    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0, acquire_timeout=2)
    with patch.object(AudioSanitizer, "_sanitize_sync", staticmethod(blocking_sanitize)):
        active = asyncio.create_task(sanitizer.sanitize("audio/wav", b"active"))
        await asyncio.wait_for(worker_entered.wait(), timeout=1)
        waiting = asyncio.create_task(sanitizer.sanitize("audio/wav", b"waiting"))
        await asyncio.sleep(0)

        release_worker = threading.Timer(0.05, block_event.set)
        release_worker.start()
        sanitizer.close()
        release_worker.join(timeout=1)

        await active
        with pytest.raises(AppException) as exc_info:
            await waiting

    assert exc_info.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY


@pytest.mark.asyncio
async def test_dispatch_failure_releases_admission_slot() -> None:
    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0)
    loop = asyncio.get_running_loop()

    with patch.object(loop, "run_in_executor", side_effect=RuntimeError("dispatch failed")):
        with pytest.raises(RuntimeError, match="dispatch failed"):
            await sanitizer.sanitize("audio/wav", b"audio")

    try:
        # A released slot lets the next request reach the parser and report its
        # invalid input, instead of being rejected as a saturated queue.
        with pytest.raises(AppException) as exc_info:
            await sanitizer.sanitize("audio/wav", b"not audio")
        assert exc_info.value.error_code is MediaErrorCode.UNSUPPORTED_MIME_TYPE
    finally:
        sanitizer.close()


@pytest.mark.asyncio
async def test_sanitizes_metadata_and_returns_audio_properties() -> None:
    class ParsedAudio:
        info = SimpleNamespace(length=1.25)

        @staticmethod
        def delete(audio_io: io.BytesIO) -> None:
            audio_io.seek(0)
            audio_io.truncate()
            audio_io.write(b"metadata-free-audio")

    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0)
    try:
        with patch.object(audio_sanitizer_module.mutagen, "File", return_value=ParsedAudio()):
            result = await sanitizer.sanitize("audio/wav", b"audio-with-metadata")
    finally:
        sanitizer.close()

    assert result == (
        b"metadata-free-audio",
        "audio/wav",
        "wav",
        AudioProperties(duration_seconds=1.25),
    )


@pytest.mark.asyncio
async def test_maps_unexpected_parser_error_to_unsupported_audio() -> None:
    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0)
    try:
        with patch.object(audio_sanitizer_module.mutagen, "File", side_effect=ValueError("parser failed")):
            with pytest.raises(AppException) as exc_info:
                await sanitizer.sanitize("audio/wav", b"audio")
    finally:
        sanitizer.close()

    assert exc_info.value.error_code is MediaErrorCode.UNSUPPORTED_MIME_TYPE
    assert isinstance(exc_info.value.__cause__, ValueError)


@pytest.mark.asyncio
async def test_invalid_audio_keeps_existing_error_contract() -> None:
    sanitizer = AudioSanitizer(max_workers=1, queue_limit=0)
    try:
        with pytest.raises(AppException) as exc_info:
            await sanitizer.sanitize("audio/wav", b"not audio")
        assert exc_info.value.error_code is MediaErrorCode.UNSUPPORTED_MIME_TYPE
    finally:
        sanitizer.close()
