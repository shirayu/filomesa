"""Bounded Pillow image transformation service with Semaphore-controlled workload."""

from __future__ import annotations

import asyncio
import io
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps, UnidentifiedImageError

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.image_transformer import ImageTransformerInterface, TransformedImageVariant
from filomesa.domain.value_objects.identifiers import ByteSize
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.domain.value_objects.media_constraints import IMAGE_MAX_PIXELS
from filomesa.infrastructure.config.bounded_offload import (
    IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
    IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS,
    IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT,
    IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS,
)
from filomesa.infrastructure.config.media_defaults import (
    DEFAULT_IMAGE_THUMBNAIL_QUALITY,
    DEFAULT_IMAGE_TRANSFORMER_QUALITY,
)
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)

# Thumbnail geometry is an infra-local detail of the generated AVIF variant set.
# The RESIZED target and decode pixel cap are domain-owned single sources of truth:
# MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX / CLIENT_IMAGE_RESIZE_MAX_BYTES
# and media_constraints.IMAGE_MAX_PIXELS.
_THUMBNAIL_SIDE = 320


class PillowImageTransformer(ImageTransformerInterface):
    """Semaphore-bounded image transformer backed by a dedicated ThreadPoolExecutor.

    The Semaphore caps the total number of concurrently executing plus queued
    conversions (max_workers + queue_limit).  When the Semaphore is exhausted the
    caller receives MEDIA_TRANSFORM_BUSY immediately rather than waiting indefinitely.

    Lifecycle:
        - Call close() (or use as an async context manager) during application
          shutdown.  After close() is called, new transform() calls raise
          MEDIA_TRANSFORM_BUSY.
        - In-flight conversions are allowed to finish because ThreadPoolExecutor
          waits for running threads; the Semaphore prevents new work from being
          dispatched while shutdown drains in-flight threads.
    """

    def __init__(
        self,
        max_workers: int = IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS,
        queue_limit: int = IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT,
        acquire_timeout: float = IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
        transform_timeout: float = IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS,
        small_image_quality_threshold_bytes: ByteSize = MediaSettingsDefaults.SMALL_IMAGE_QUALITY_THRESHOLD_BYTES,
        small_image_quality: int = MediaSettingsDefaults.SMALL_IMAGE_QUALITY,
    ) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="media-image")
        self._semaphore = asyncio.Semaphore(max_workers + queue_limit)
        self._acquire_timeout = acquire_timeout
        self._transform_timeout = transform_timeout
        self._small_image_quality_threshold_bytes = small_image_quality_threshold_bytes
        self._small_image_quality = small_image_quality
        self._closed = False

    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        """Dispatch image transformation with bounded concurrency.

        Raises:
            AppException(MEDIA_TRANSFORM_BUSY): When the queue is saturated or
                the service has been shut down.
        """
        if self._closed:
            raise AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "Image transformer is shutting down")

        return await self.transform_with_quality(
            raw_data,
            small_image_quality_threshold_bytes=self._small_image_quality_threshold_bytes,
            small_image_quality=self._small_image_quality,
        )

    async def transform_with_quality(
        self,
        raw_data: bytes,
        *,
        small_image_quality_threshold_bytes: ByteSize,
        small_image_quality: int,
    ) -> tuple[TransformedImageVariant, ...]:
        """Transform using the current caller-owned runtime quality settings."""
        if self._closed:
            raise AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "Image transformer is shutting down")
        try:
            await asyncio.wait_for(
                self._semaphore.acquire(),
                timeout=self._acquire_timeout,
            )
        except TimeoutError as err:
            raise AppException(
                MediaErrorCode.MEDIA_TRANSFORM_BUSY,
                "Image transformation queue is full; please retry later",
            ) from err

        try:
            loop = asyncio.get_running_loop()
            future = loop.run_in_executor(
                self._executor,
                self._transform_sync,
                raw_data,
                small_image_quality_threshold_bytes,
                small_image_quality,
            )
            # The slot is owned by the underlying future's lifetime, not by this
            # coroutine's await. It must be released exactly once, when the
            # executor future itself completes, regardless of whether the
            # caller times out or is cancelled while waiting on it.
            future.add_done_callback(lambda _: self._semaphore.release())
        except BaseException:
            self._semaphore.release()
            raise

        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout=self._transform_timeout)
        except TimeoutError as err:
            # The thread continues running until it finishes; the done-callback
            # above releases the slot once, when that eventually happens.
            logger.warning("Image transformation timed out after %.1fs; caller notified", self._transform_timeout)
            raise AppException(
                MediaErrorCode.MEDIA_TRANSFORM_BUSY,
                "Image transformation timed out; please retry later",
            ) from err

    def close(self) -> None:
        """Signal shutdown and wait for in-flight threads to finish."""
        self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=True)

    @staticmethod
    def _transform_sync(
        raw_data: bytes,
        small_image_quality_threshold_bytes: ByteSize = MediaSettingsDefaults.SMALL_IMAGE_QUALITY_THRESHOLD_BYTES,
        small_image_quality: int = MediaSettingsDefaults.SMALL_IMAGE_QUALITY,
    ) -> tuple[TransformedImageVariant, ...]:
        resize_max_side_px = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
        resize_max_bytes = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
        try:
            with Image.open(io.BytesIO(raw_data)) as source:
                width, height = source.size
                if width * height > IMAGE_MAX_PIXELS:
                    raise AppException(
                        MediaErrorCode.FILE_TOO_LARGE,
                        f"Image resolution exceeds {IMAGE_MAX_PIXELS:,} pixels",
                    )
                source.load()
                image = ImageOps.exif_transpose(source)
                image = _normalize_image_mode(image)
                original_quality = (
                    small_image_quality
                    if len(raw_data) <= small_image_quality_threshold_bytes
                    else DEFAULT_IMAGE_TRANSFORMER_QUALITY
                )
                variants = [_encode(MediaVariantKind.ORIGINAL, image, quality=original_quality)]
                # Variant inclusion is decided purely by resolution, not by comparing
                # encoded byte sizes: RESIZED/THUMBNAIL exist to cap resolution, and a
                # high-quality ORIGINAL can legitimately encode smaller than a lower-quality
                # downscaled variant for low-entropy source images.
                if max(image.size) > resize_max_side_px or len(raw_data) > resize_max_bytes:
                    resized = image.copy()
                    resized.thumbnail((resize_max_side_px, resize_max_side_px), Image.Resampling.LANCZOS)
                    variants.append(_encode(MediaVariantKind.RESIZED, resized))
                if max(image.size) > _THUMBNAIL_SIDE:
                    thumbnail = image.copy()
                    thumbnail.thumbnail((_THUMBNAIL_SIDE, _THUMBNAIL_SIDE), Image.Resampling.LANCZOS)
                    variants.append(
                        _encode(MediaVariantKind.THUMBNAIL, thumbnail, quality=DEFAULT_IMAGE_THUMBNAIL_QUALITY)
                    )
                return tuple(variants)
        except AppException:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise AppException(MediaErrorCode.UNSUPPORTED_MIME_TYPE, "Invalid or unsupported image") from exc


def _normalize_image_mode(image: Image.Image) -> Image.Image:
    target_mode = "RGBA" if _has_alpha_or_transparency(image) else "RGB"
    return image.convert(target_mode)


def _has_alpha_or_transparency(image: Image.Image) -> bool:
    return "A" in image.getbands() or "transparency" in image.info


def _encode(
    kind: MediaVariantKind,
    image: Image.Image,
    quality: int = DEFAULT_IMAGE_TRANSFORMER_QUALITY,
) -> TransformedImageVariant:
    output = io.BytesIO()
    image.save(output, format="AVIF", quality=quality)
    return TransformedImageVariant(
        kind=kind,
        data=output.getvalue(),
        content_type="image/avif",
        extension="avif",
        properties=ImageProperties(width=image.width, height=image.height),
    )
