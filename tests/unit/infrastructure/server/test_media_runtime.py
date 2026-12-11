"""Tests for runtime media settings helpers."""

from __future__ import annotations

import asyncio
import io
import threading
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.value_objects.system_config import ExportLimitSettings, MediaSettings
from filomesa.infrastructure.media.image_transformer import PillowImageTransformer
from filomesa.infrastructure.media.remote_transformer import (
    RemoteAudioSanitizer,
    RemoteImageTransformer,
    RemoteMediaTransformClient,
)
from filomesa.infrastructure.server.media_runtime import (
    apply_export_runtime_settings,
    apply_media_runtime_settings,
    build_image_transformer,
    close_media_runtime_transformers,
    initialize_media_runtime_state,
)
from tests.settings_factory import make_test_settings


class _CloseTrackingTransformer:
    def __init__(self) -> None:
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1


class _FailingCloseTransformer:
    def __init__(self) -> None:
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1
        raise RuntimeError("close failed")


def _image(width: int, height: int) -> bytes:
    image = Image.new("RGB", (width, height), "red")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_apply_media_runtime_settings_retires_old_transformer_without_closing() -> None:
    state = State()
    state.settings = make_test_settings()
    old_transformer = _CloseTrackingTransformer()
    state.image_transformer = old_transformer

    next_settings = apply_media_runtime_settings(
        state,
        MediaSettings(small_image_quality=99, small_image_quality_threshold_bytes=123_456),
    )

    try:
        assert state.settings is next_settings
        assert state.settings.media.small_image_quality == 99
        assert state.image_transformer is not old_transformer
        assert state.retired_image_transformers == [old_transformer]
        assert old_transformer.close_calls == 0
    finally:
        close_media_runtime_transformers(state)


def test_apply_export_runtime_settings_updates_request_visible_limits() -> None:
    state = State()
    state.settings = make_test_settings()

    next_settings = apply_export_runtime_settings(state, ExportLimitSettings(zip_max_sessions=77))

    assert state.settings is next_settings
    assert state.settings.export.zip_max_sessions == 77


def test_apply_export_runtime_settings_requires_initialized_settings() -> None:
    state = State()

    with pytest.raises(AppException) as exc_info:
        apply_export_runtime_settings(state, ExportLimitSettings())

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_apply_media_runtime_settings_without_existing_transformer_creates_no_retired() -> None:
    state = State()
    state.settings = make_test_settings()

    next_settings = apply_media_runtime_settings(state, MediaSettings(small_image_quality=88))

    try:
        assert state.settings is next_settings
        assert state.settings.media.small_image_quality == 88
        assert isinstance(state.image_transformer, PillowImageTransformer)
        assert getattr(state, "retired_image_transformers", None) is None
    finally:
        close_media_runtime_transformers(state)


def test_remote_image_quality_settings_are_rebuilt_from_current_runtime_values() -> None:
    state = State()
    state.settings = make_test_settings().model_copy(update={"media_transform_endpoint": "http://transform:41001"})
    state.media_transform_client = MagicMock(spec=RemoteMediaTransformClient)
    state.retired_image_transformers = []
    state.image_transformer = build_image_transformer(state.settings, state.media_transform_client)

    next_settings = apply_media_runtime_settings(
        state,
        MediaSettings(small_image_quality=88, small_image_quality_threshold_bytes=456_789),
    )

    assert next_settings.media.small_image_quality == 88
    assert isinstance(state.image_transformer, RemoteImageTransformer)
    assert state.image_transformer._quality.small_image_quality == 88
    assert state.image_transformer._quality.small_image_quality_threshold_bytes == 456_789
    close_media_runtime_transformers(state)


@pytest.mark.asyncio
async def test_initialize_media_runtime_state_creates_shared_remote_audio_adapter() -> None:
    state = State()
    state.settings = make_test_settings().model_copy(update={"media_transform_endpoint": "http://transform:41001"})

    initialize_media_runtime_state(state)

    try:
        assert isinstance(state.media_transform_client, RemoteMediaTransformClient)
        assert isinstance(state.audio_sanitizer, RemoteAudioSanitizer)
        assert state.audio_sanitizer._client is state.media_transform_client
    finally:
        await state.media_transform_client.aclose()


def test_build_remote_image_transformer_requires_shared_client() -> None:
    settings = make_test_settings().model_copy(update={"media_transform_endpoint": "http://transform:41001"})

    with pytest.raises(AppException) as exc_info:
        build_image_transformer(settings)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_apply_media_runtime_settings_leaves_state_unchanged_when_build_fails() -> None:
    state = State()
    settings = make_test_settings()
    old_transformer = _CloseTrackingTransformer()
    state.settings = settings
    state.image_transformer = old_transformer

    with (
        patch(
            "filomesa.infrastructure.server.media_runtime.build_image_transformer",
            side_effect=RuntimeError("build failed"),
        ),
        pytest.raises(RuntimeError, match="build failed"),
    ):
        apply_media_runtime_settings(state, MediaSettings(small_image_quality=99))

    assert state.settings is settings
    assert state.image_transformer is old_transformer
    assert getattr(state, "retired_image_transformers", None) is None
    assert old_transformer.close_calls == 0


def test_apply_media_runtime_settings_requires_initialized_settings() -> None:
    state = State()
    old_transformer = _CloseTrackingTransformer()
    state.image_transformer = old_transformer

    with pytest.raises(AppException) as exc_info:
        apply_media_runtime_settings(state, MediaSettings(small_image_quality=99))

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert getattr(state, "settings", None) is None
    assert state.image_transformer is old_transformer
    assert getattr(state, "retired_image_transformers", None) is None


def test_apply_media_runtime_settings_rejects_non_closeable_current_transformer() -> None:
    state = State()
    settings = make_test_settings()
    invalid_transformer = object()
    state.settings = settings
    state.image_transformer = invalid_transformer

    with pytest.raises(AppException) as exc_info:
        apply_media_runtime_settings(state, MediaSettings(small_image_quality=99))

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert state.settings is settings
    assert state.image_transformer is invalid_transformer
    assert getattr(state, "retired_image_transformers", None) is None


@pytest.mark.parametrize(
    "invalid_retired",
    [object(), [object()]],
    ids=["not-list", "non-closeable-member"],
)
def test_apply_media_runtime_settings_rejects_invalid_retired_transformers_without_state_change(
    invalid_retired: object,
) -> None:
    state = State()
    settings = make_test_settings()
    old_transformer = _CloseTrackingTransformer()
    state.settings = settings
    state.image_transformer = old_transformer
    state.retired_image_transformers = invalid_retired

    with pytest.raises(AppException) as exc_info:
        apply_media_runtime_settings(state, MediaSettings(small_image_quality=99))

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert state.settings is settings
    assert state.image_transformer is old_transformer
    assert state.retired_image_transformers is invalid_retired


def test_close_media_runtime_transformers_closes_current_and_retired_after_failures() -> None:
    state = State()
    current = _CloseTrackingTransformer()
    failing_retired = _FailingCloseTransformer()
    succeeding_retired = _CloseTrackingTransformer()
    state.image_transformer = current
    state.retired_image_transformers = [failing_retired, succeeding_retired]

    close_media_runtime_transformers(state)

    assert current.close_calls == 1
    assert failing_retired.close_calls == 1
    assert succeeding_retired.close_calls == 1
    assert state.retired_image_transformers == []


def test_close_media_runtime_transformers_rejects_non_closeable_current_transformer() -> None:
    state = State()
    invalid_transformer = object()
    retired_transformer = _CloseTrackingTransformer()
    state.image_transformer = invalid_transformer
    state.retired_image_transformers = [retired_transformer]

    with pytest.raises(AppException) as exc_info:
        close_media_runtime_transformers(state)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert state.image_transformer is invalid_transformer
    assert state.retired_image_transformers == [retired_transformer]
    assert retired_transformer.close_calls == 0


def test_close_media_runtime_transformers_closes_retired_without_current() -> None:
    state = State()
    retired = _CloseTrackingTransformer()
    state.retired_image_transformers = [retired]

    close_media_runtime_transformers(state)

    assert retired.close_calls == 1
    assert state.retired_image_transformers == []


def test_close_media_runtime_transformers_continues_after_audio_sanitizer_failure() -> None:
    state = State()
    sanitizer = _FailingCloseTransformer()
    state.audio_sanitizer = sanitizer
    state.retired_image_transformers = []

    close_media_runtime_transformers(state)

    assert sanitizer.close_calls == 1
    assert getattr(state, "retired_image_transformers", None) == []


def test_initialize_media_runtime_state_sets_empty_retired_transformers() -> None:
    state = State()

    initialize_media_runtime_state(state)

    assert state.retired_image_transformers == []


@pytest.mark.asyncio
async def test_runtime_swap_does_not_close_transformer_waiting_requests_still_use() -> None:
    block_event = threading.Event()
    loop = asyncio.get_running_loop()
    worker_entered = asyncio.Event()
    original_transform = PillowImageTransformer._transform_sync

    def blocking_transform(raw_data: bytes, *args: int) -> tuple[TransformedImageVariant, ...]:
        # Entering the worker thread proves the first transform holds a slot.
        loop.call_soon_threadsafe(worker_entered.set)
        block_event.wait(timeout=10)
        return original_transform(raw_data, *args)

    state = State()
    state.settings = make_test_settings()
    old_transformer = PillowImageTransformer(max_workers=1, queue_limit=1, acquire_timeout=1.0)
    state.image_transformer = old_transformer
    raw = _image(100, 100)

    with patch.object(PillowImageTransformer, "_transform_sync", staticmethod(blocking_transform)):
        first_task = asyncio.create_task(old_transformer.transform(raw))
        await asyncio.wait_for(worker_entered.wait(), timeout=5)
        second_task = asyncio.create_task(old_transformer.transform(raw))
        # Let the second task start and bind to the old transformer.
        await asyncio.sleep(0)

        apply_media_runtime_settings(state, MediaSettings(small_image_quality=99))

        assert state.retired_image_transformers == [old_transformer]
        assert first_task.done() is False
        assert second_task.done() is False

        block_event.set()
        try:
            await asyncio.wait_for(asyncio.gather(first_task, second_task), timeout=5)
        finally:
            close_media_runtime_transformers(state)
