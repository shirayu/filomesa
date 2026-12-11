"""Tests for bounded AVIF image transformation service with Semaphore workload control."""

from __future__ import annotations

import asyncio
import io
import warnings
from unittest.mock import patch

import pytest
from PIL import Image

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.domain.value_objects.media_constraints import IMAGE_MAX_PIXELS
from filomesa.infrastructure.media import image_transformer as image_transformer_module
from filomesa.infrastructure.media.image_transformer import PillowImageTransformer


def _image(width: int, height: int, mode: str = "RGB") -> bytes:
    image = Image.new(mode, (width, height), (255, 0, 0, 128) if mode == "RGBA" else "red")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _transparent_palette_png() -> bytes:
    image = Image.new("P", (16, 16), 0)
    image.putpalette([255, 0, 0, 0, 0, 0])
    image.info["transparency"] = bytes([128, 0])
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@pytest.mark.asyncio
async def test_generates_avif_original_resized_and_thumbnail_from_one_input() -> None:
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    try:
        variants = await transformer.transform(_image(2400, 1200))
    finally:
        transformer.close()

    assert [variant.kind for variant in variants] == [
        MediaVariantKind.ORIGINAL,
        MediaVariantKind.RESIZED,
        MediaVariantKind.THUMBNAIL,
    ]
    assert all(variant.content_type == "image/avif" for variant in variants)
    assert variants[1].properties.width == 2048
    assert variants[2].properties.width == 320


@pytest.mark.asyncio
async def test_preserves_alpha_when_encoding_avif() -> None:
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    try:
        variants = await transformer.transform(_image(400, 200, "RGBA"))
    finally:
        transformer.close()

    with Image.open(io.BytesIO(variants[0].data)) as decoded:
        assert "A" in decoded.getbands()


@pytest.mark.asyncio
async def test_preserves_alpha_for_transparent_palette_png_without_pillow_warning() -> None:
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            variants = await transformer.transform(_transparent_palette_png())
    finally:
        transformer.close()

    with Image.open(io.BytesIO(variants[0].data)) as decoded:
        assert "A" in decoded.getbands()


@pytest.mark.asyncio
async def test_raises_busy_when_queue_is_saturated() -> None:
    """When max_workers=1 and queue_limit=0 the second concurrent call must fail immediately."""
    import threading

    # Use a threading Event to keep the first transform stuck in the thread pool
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()

    original_transform = PillowImageTransformer._transform_sync

    def blocking_transform(raw_data: bytes, *args: int) -> tuple[TransformedImageVariant, ...]:
        # Entering the worker thread proves the semaphore slot is held.
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=10)  # Wait until we unblock it
        return original_transform(raw_data, *args)

    transformer = PillowImageTransformer(max_workers=1, queue_limit=0, acquire_timeout=0.2)
    raw = _image(100, 100)

    with patch.object(PillowImageTransformer, "_transform_sync", staticmethod(blocking_transform)):
        # Start a task that will hold the only semaphore slot
        first_task = asyncio.create_task(transformer.transform(raw))
        # Wait until the first task actually holds the semaphore slot
        await asyncio.wait_for(worker_entered.wait(), timeout=5)
        try:
            with pytest.raises(AppException) as exc_info:
                await transformer.transform(raw)
            assert exc_info.value.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY
        finally:
            block_event.set()  # Unblock the first task
            await first_task
            transformer.close()


@pytest.mark.asyncio
async def test_raises_busy_after_close() -> None:
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    transformer.close()
    with pytest.raises(AppException) as exc_info:
        await transformer.transform(_image(100, 100))
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY


@pytest.mark.asyncio
async def test_transform_with_quality_rejects_work_after_close() -> None:
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    transformer.close()

    with pytest.raises(AppException) as exc_info:
        await transformer.transform_with_quality(
            _image(100, 100),
            small_image_quality_threshold_bytes=0,
            small_image_quality=85,
        )

    assert exc_info.value.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY


@pytest.mark.asyncio
async def test_rejects_image_over_decode_pixel_limit() -> None:
    class OversizedImage:
        size = (IMAGE_MAX_PIXELS + 1, 1)

        def __enter__(self) -> OversizedImage:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    try:
        with patch.object(image_transformer_module.Image, "open", return_value=OversizedImage()):
            with pytest.raises(AppException) as exc_info:
                await transformer.transform(b"oversized-image-header")
    finally:
        transformer.close()

    assert exc_info.value.error_code is MediaErrorCode.FILE_TOO_LARGE


@pytest.mark.asyncio
async def test_maps_unidentified_image_to_unsupported_mime_type() -> None:
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    try:
        with pytest.raises(AppException) as exc_info:
            await transformer.transform(b"not an image")
    finally:
        transformer.close()

    assert exc_info.value.error_code is MediaErrorCode.UNSUPPORTED_MIME_TYPE


@pytest.mark.asyncio
async def test_semaphore_released_after_successful_transform() -> None:  # lint: allow-no-assert - second call no BUSY
    """Verify the semaphore slot is released so subsequent calls succeed."""
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    try:
        raw = _image(100, 100)
        await transformer.transform(raw)
        # Second call should succeed because the slot was released
        await transformer.transform(raw)
    finally:
        transformer.close()


@pytest.mark.asyncio
async def test_small_image_uses_configured_high_quality() -> None:
    """Original data at or below the threshold is encoded with small_image_quality."""
    captured: dict[str, int] = {}
    original_encode = image_transformer_module._encode

    def spy_encode(kind: MediaVariantKind, image: Image.Image, quality: int = 85) -> TransformedImageVariant:
        if kind == MediaVariantKind.ORIGINAL:
            captured["quality"] = quality
        return original_encode(kind, image, quality)

    raw = _image(100, 100)
    transformer = PillowImageTransformer(
        max_workers=1,
        queue_limit=0,
        small_image_quality_threshold_bytes=len(raw),
        small_image_quality=95,
    )
    try:
        with patch.object(image_transformer_module, "_encode", side_effect=spy_encode):
            await transformer.transform(raw)
    finally:
        transformer.close()

    assert captured["quality"] == 95


@pytest.mark.asyncio
async def test_large_image_keeps_default_quality() -> None:
    """Original data above the threshold keeps the existing default quality."""
    captured: dict[str, int] = {}
    original_encode = image_transformer_module._encode

    def spy_encode(kind: MediaVariantKind, image: Image.Image, quality: int = 85) -> TransformedImageVariant:
        if kind == MediaVariantKind.ORIGINAL:
            captured["quality"] = quality
        return original_encode(kind, image, quality)

    raw = _image(100, 100)
    transformer = PillowImageTransformer(
        max_workers=1,
        queue_limit=0,
        small_image_quality_threshold_bytes=len(raw) - 1,
        small_image_quality=95,
    )
    try:
        with patch.object(image_transformer_module, "_encode", side_effect=spy_encode):
            await transformer.transform(raw)
    finally:
        transformer.close()

    assert captured["quality"] == 85


@pytest.mark.asyncio
async def test_default_original_and_thumbnail_qualities_remain_eighty_five_and_seventy_eight() -> None:
    captured: dict[MediaVariantKind, int] = {}
    original_encode = image_transformer_module._encode

    def spy_encode(kind: MediaVariantKind, image: Image.Image, quality: int = 85) -> TransformedImageVariant:
        captured[kind] = quality
        return original_encode(kind, image, quality)

    transformer = PillowImageTransformer(max_workers=1, queue_limit=0, small_image_quality_threshold_bytes=0)
    try:
        with patch.object(image_transformer_module, "_encode", side_effect=spy_encode):
            await transformer.transform(_image(400, 400))
    finally:
        transformer.close()

    assert captured[MediaVariantKind.ORIGINAL] == 85
    assert captured[MediaVariantKind.THUMBNAIL] == 78


def test_transform_sync_keeps_resized_and_thumbnail_even_if_encoded_larger() -> None:
    """Variant inclusion is decided by resolution, not by comparing encoded byte sizes.

    A high-quality ORIGINAL can legitimately encode smaller than a lower-quality
    downscaled variant for low-entropy source images; RESIZED/THUMBNAIL must still
    be produced because their purpose is capping resolution, not minimizing bytes.
    """
    original_encode = image_transformer_module._encode

    def oversized_encode(kind: MediaVariantKind, image: Image.Image, quality: int = 85) -> TransformedImageVariant:
        if kind == MediaVariantKind.ORIGINAL:
            return original_encode(kind, image, quality)
        return TransformedImageVariant(
            kind=kind,
            data=b"x" * 10_000_000,
            content_type="image/avif",
            extension="avif",
            properties=ImageProperties(width=image.width, height=image.height),
        )

    with patch.object(image_transformer_module, "_encode", side_effect=oversized_encode):
        variants = PillowImageTransformer._transform_sync(_image(2400, 1200))

    assert [variant.kind for variant in variants] == [
        MediaVariantKind.ORIGINAL,
        MediaVariantKind.RESIZED,
        MediaVariantKind.THUMBNAIL,
    ]


@pytest.mark.asyncio
async def test_raises_busy_when_transform_exceeds_timeout() -> None:
    """A conversion that runs longer than transform_timeout must raise MEDIA_TRANSFORM_BUSY."""
    import threading

    block_event = threading.Event()
    original_transform = PillowImageTransformer._transform_sync

    def blocking_transform(raw_data: bytes, *args: int) -> tuple[TransformedImageVariant, ...]:
        block_event.wait(timeout=10)
        return original_transform(raw_data, *args)

    transformer = PillowImageTransformer(max_workers=1, queue_limit=0, transform_timeout=0.05)
    raw = _image(100, 100)

    with patch.object(PillowImageTransformer, "_transform_sync", staticmethod(blocking_transform)):
        try:
            with pytest.raises(AppException) as exc_info:
                await transformer.transform(raw)
            assert exc_info.value.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY
        finally:
            block_event.set()
            transformer.close()


@pytest.mark.asyncio
async def test_dispatch_failure_after_semaphore_acquire_releases_the_slot() -> None:
    """If dispatching the executor future itself raises, the acquired slot must be released."""
    transformer = PillowImageTransformer(max_workers=1, queue_limit=0)
    raw = _image(100, 100)

    loop = asyncio.get_running_loop()
    with patch.object(loop, "run_in_executor", side_effect=RuntimeError("dispatch failed")):
        with pytest.raises(RuntimeError, match="dispatch failed"):
            await transformer.transform(raw)

    try:
        # The slot must have been released by the except BaseException branch;
        # a normal transform must now succeed rather than raising BUSY.
        variants = await transformer.transform(raw)
        assert variants[0].kind == MediaVariantKind.ORIGINAL
    finally:
        transformer.close()


@pytest.mark.asyncio
async def test_admission_slot_held_until_underlying_transform_completes_after_timeout() -> None:
    """The semaphore slot must stay occupied until the underlying blocked work finishes.

    With max_workers=1, queue_limit=0, a caller that times out must not free the
    slot immediately: the underlying executor future is still running. A second
    caller issued while that future is still blocked must be rejected as BUSY.
    Only once the blocked work is released and the future resolves may the slot
    become available for a new transform.
    """
    import threading

    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()
    original_transform = PillowImageTransformer._transform_sync

    def blocking_transform(raw_data: bytes, *args: int) -> tuple[TransformedImageVariant, ...]:
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=10)
        return original_transform(raw_data, *args)

    transformer = PillowImageTransformer(max_workers=1, queue_limit=0, acquire_timeout=0.2, transform_timeout=0.05)
    raw = _image(100, 100)

    with patch.object(PillowImageTransformer, "_transform_sync", staticmethod(blocking_transform)):
        try:
            with pytest.raises(AppException) as exc_info:
                await transformer.transform(raw)
            assert exc_info.value.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY

            await asyncio.wait_for(worker_entered.wait(), timeout=5)

            # The underlying transform is still blocked; the slot must still be held,
            # so the second call must fail on semaphore acquisition (BUSY) after
            # waiting the full acquire_timeout, not by independently timing out
            # its own transform after the shorter transform_timeout.
            start = loop.time()
            with pytest.raises(AppException) as second_exc_info:
                await transformer.transform(raw)
            elapsed = loop.time() - start
            assert second_exc_info.value.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY
            assert elapsed >= 0.15, "second call should block for acquire_timeout, not fail fast via transform_timeout"
        finally:
            block_event.set()

        # Once the blocked work resolves, the slot is released and a new
        # transform can succeed. Retry the acquire with a short per-attempt
        # timeout instead of a real sleep, to absorb the done-callback release
        # scheduling without an arbitrary fixed wait.
        transformer._acquire_timeout = 0.05
        variants: tuple[TransformedImageVariant, ...] | None = None
        for _ in range(100):
            try:
                variants = await transformer.transform(raw)
                break
            except AppException as exc:
                assert exc.error_code == MediaErrorCode.MEDIA_TRANSFORM_BUSY
        assert variants is not None, "slot was never released after underlying transform completed"
        assert variants[0].kind == MediaVariantKind.ORIGINAL

        transformer.close()
