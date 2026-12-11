"""Mutagen-backed audio metadata sanitizer."""

import asyncio
import io
import logging
from concurrent.futures import ThreadPoolExecutor

import mutagen

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.media_storage import AudioProperties
from filomesa.domain.value_objects.media_constraints import ext_from_mime
from filomesa.infrastructure.config.bounded_offload import (
    IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
    IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS,
    IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT,
    IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS,
)

logger = logging.getLogger(__name__)


class AudioSanitizer(AudioSanitizerInterface):
    """Remove metadata through a bounded executor-backed audio parser."""

    def __init__(
        self,
        max_workers: int = IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS,
        queue_limit: int = IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT,
        acquire_timeout: float = IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
        transform_timeout: float = IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS,
    ) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="media-audio")
        self._semaphore = asyncio.Semaphore(max_workers + queue_limit)
        self._acquire_timeout = acquire_timeout
        self._transform_timeout = transform_timeout
        self._closed = False

    async def sanitize(self, content_type: str, raw_data: bytes) -> tuple[bytes, str, str, AudioProperties | None]:
        """Dispatch metadata removal with bounded concurrency and deadlines."""
        if self._closed:
            raise AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "Audio sanitizer is shutting down")
        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self._acquire_timeout)
        except TimeoutError as err:
            raise AppException(
                MediaErrorCode.MEDIA_TRANSFORM_BUSY,
                "Audio sanitization queue is full; please retry later",
            ) from err

        if self._closed:
            self._semaphore.release()
            raise AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "Audio sanitizer is shutting down")

        try:
            loop = asyncio.get_running_loop()
            future = loop.run_in_executor(self._executor, self._sanitize_sync, content_type, raw_data)
            future.add_done_callback(lambda _: self._semaphore.release())
        except BaseException:
            self._semaphore.release()
            raise

        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout=self._transform_timeout)
        except TimeoutError as err:
            logger.warning("Audio sanitization timed out after %.1fs; caller notified", self._transform_timeout)
            raise AppException(
                MediaErrorCode.MEDIA_TRANSFORM_BUSY,
                "Audio sanitization timed out; please retry later",
            ) from err

    def close(self) -> None:
        """Stop accepting work and wait for in-flight parser calls to finish."""
        self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=True)

    @staticmethod
    def _sanitize_sync(content_type: str, raw_data: bytes) -> tuple[bytes, str, str, AudioProperties | None]:
        try:
            audio_io = io.BytesIO(raw_data)
            audio = mutagen.File(audio_io)  # pyright: ignore[reportUnknownMemberType]  # Mutagen parser return type varies by audio format.
            if audio is None:
                raise AppException(MediaErrorCode.UNSUPPORTED_MIME_TYPE, "Invalid or corrupt audio file")

            audio.delete(audio_io)  # pyright: ignore[reportUnknownMemberType]  # Mutagen parser return type varies by audio format.
            audio_io.seek(0)
            duration = getattr(getattr(audio, "info", None), "length", None)
            properties = AudioProperties(duration_seconds=float(duration)) if duration is not None else None
            return audio_io.getvalue(), content_type, ext_from_mime(content_type), properties
        except AppException:
            raise
        except Exception as exc:
            logger.warning("Audio sanitization failed", exc_info=exc)
            raise AppException(
                MediaErrorCode.UNSUPPORTED_MIME_TYPE,
                "Invalid audio file or unsupported format",
            ) from exc
