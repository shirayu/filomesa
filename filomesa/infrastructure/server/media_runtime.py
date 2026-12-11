"""Runtime media settings application helpers."""

from typing import Protocol, runtime_checkable

from pydantic import TypeAdapter
from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.value_objects.system_config import ExportLimitSettings, MediaSettings
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.media.audio_sanitizer import AudioSanitizer
from filomesa.infrastructure.media.image_transformer import PillowImageTransformer
from filomesa.infrastructure.media.remote_transformer import (
    RemoteAudioSanitizer,
    RemoteImageQuality,
    RemoteImageTransformer,
    RemoteMediaTransformClient,
)

logger = get_logger(__name__)
_RETIRED_TRANSFORMER_ADAPTER: TypeAdapter[list[object]] = TypeAdapter(list[object])


@runtime_checkable
class _CloseableTransformer(Protocol):
    def close(self) -> None: ...  # pragma: no cover


def initialize_media_runtime_state(state: State) -> None:
    """Initialize mutable media runtime state owned by the FastAPI app."""
    state.retired_image_transformers = []
    endpoint = getattr(getattr(state, "settings", None), "media_transform_endpoint", None)
    if endpoint:
        client = RemoteMediaTransformClient(str(endpoint))
        state.media_transform_client = client
        state.audio_sanitizer = RemoteAudioSanitizer(client)
    else:
        state.media_transform_client = None
        state.audio_sanitizer = AudioSanitizer()


def build_image_transformer(
    settings: Settings,
    remote_client: RemoteMediaTransformClient | None = None,
) -> ImageTransformerInterface:
    """Build the image transformer from current runtime settings."""
    transformer_settings = settings.maintenance.image_transformer
    media_settings = settings.media
    endpoint = settings.media_transform_endpoint
    if endpoint:
        if remote_client is None:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "media transform client is not initialized")
        return RemoteImageTransformer(
            remote_client,
            RemoteImageQuality(
                small_image_quality_threshold_bytes=media_settings.small_image_quality_threshold_bytes,
                small_image_quality=media_settings.small_image_quality,
            ),
        )
    return PillowImageTransformer(
        max_workers=transformer_settings.max_workers,
        queue_limit=transformer_settings.queue_limit,
        acquire_timeout=transformer_settings.acquire_timeout,
        transform_timeout=transformer_settings.transform_timeout,
        small_image_quality_threshold_bytes=media_settings.small_image_quality_threshold_bytes,
        small_image_quality=media_settings.small_image_quality,
    )


def apply_media_runtime_settings(state: State, media_settings: MediaSettings) -> Settings:
    """Apply persisted media settings to request-visible runtime state.

    The new settings and transformer are prepared before mutating app state so
    construction failures leave the old runtime intact. The old transformer is
    retained until lifespan shutdown because close() waits synchronously for the
    executor and can break requests that already captured the old instance.
    """
    current_settings = getattr(state, "settings", None)
    if not isinstance(current_settings, Settings):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "media runtime settings are not initialized")
    old_transformer = getattr(state, "image_transformer", None)
    if old_transformer is not None and not isinstance(old_transformer, _CloseableTransformer):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "media runtime transformer is invalid")
    retired_transformers = _validate_retired_image_transformers(state) if old_transformer is not None else None

    next_settings = current_settings.model_copy(update={"media": media_settings})
    next_transformer = build_image_transformer(next_settings, getattr(state, "media_transform_client", None))

    state.settings = next_settings
    state.image_transformer = next_transformer

    if retired_transformers is not None and old_transformer is not None:
        retired_transformers.append(old_transformer)
        state.retired_image_transformers = retired_transformers

    return next_settings


def apply_export_runtime_settings(state: State, export_settings: ExportLimitSettings) -> Settings:
    """Apply persisted export limits to request-visible runtime state."""
    current_settings = getattr(state, "settings", None)
    if not isinstance(current_settings, Settings):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "export runtime settings are not initialized")
    next_settings = current_settings.model_copy(update={"export": export_settings})
    state.settings = next_settings
    return next_settings


def close_media_runtime_transformers(state: State) -> None:
    """Close current and retired image transformers during application shutdown."""
    transformers: list[tuple[str, _CloseableTransformer]] = []
    current_transformer = getattr(state, "image_transformer", None)
    if current_transformer is not None and not isinstance(current_transformer, _CloseableTransformer):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "media runtime transformer is invalid")
    if current_transformer is not None:
        transformers.append(("current", current_transformer))
    transformers.extend(("retired", transformer) for transformer in _retired_image_transformers(state))

    for label, transformer in transformers:
        try:
            transformer.close()
        except Exception:
            logger.warning("Failed to close %s image transformer during shutdown", label, exc_info=True)

    audio_sanitizer = getattr(state, "audio_sanitizer", None)
    if audio_sanitizer is not None:
        try:
            audio_sanitizer.close()
        except Exception:
            logger.warning("Failed to close audio sanitizer during shutdown", exc_info=True)

    state.retired_image_transformers = []


def _retired_image_transformers(state: State) -> list[_CloseableTransformer]:
    typed_retired = _validate_retired_image_transformers(state)
    state.retired_image_transformers = typed_retired
    return typed_retired


def _validate_retired_image_transformers(state: State) -> list[_CloseableTransformer]:
    retired = getattr(state, "retired_image_transformers", None)
    if retired is None:
        return []
    if not isinstance(retired, list):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "retired media runtime transformers are invalid")
    typed_retired: list[_CloseableTransformer] = []
    for item in _RETIRED_TRANSFORMER_ADAPTER.validate_python(retired):
        if not isinstance(item, _CloseableTransformer):
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "retired media runtime transformer is invalid")
        typed_retired.append(item)
    return typed_retired
