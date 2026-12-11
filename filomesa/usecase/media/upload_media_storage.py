"""Storage helpers for media upload use cases."""

from __future__ import annotations

import logging
from typing import BinaryIO

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import (
    AudioProperties,
    BlobAttributes,
    ImageProperties,
    MediaStorageInterface,
)
from filomesa.domain.services.storage_error_code import extract_storage_error_code
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey

logger = logging.getLogger(__name__)


async def put_storage_object(
    *,
    storage: MediaStorageInterface,
    key: MediaObjectKey,
    data: BinaryIO,
    content_type: str,
    filename: str | None,
    image_properties: ImageProperties | None = None,
    audio_properties: AudioProperties | None = None,
) -> None:
    try:
        await storage.put(
            key,
            data,
            content_type,
            attributes=BlobAttributes(original_filename=filename),
            image_properties=image_properties,
            audio_properties=audio_properties,
        )
    except AppException:
        raise
    except Exception as exc:
        logger.warning(
            "Failed to store uploaded media object",
            extra={
                "event": "media_upload_storage_put_failed",
                "failure_phase": "storage_put",
                "storage_key": key.to_wire_value(),
                "content_type": content_type,
                "original_filename": filename,
                "cause_type": type(exc).__name__,
                "storage_error_code": extract_storage_error_code(exc),
            },
            exc_info=True,
        )
        raise AppException(MediaErrorCode.STORAGE_ERROR, "Failed to store uploaded media object") from exc


async def delete_after_failed_db_create(
    *,
    storage: MediaStorageInterface,
    key: MediaObjectKey,
    user_id: UserId,
    media_asset_id: MediaAssetId,
    phase: str,
    cause: BaseException,
) -> None:
    try:
        await storage.delete(key)
    except Exception:
        logger.warning(
            "Failed to roll back uploaded media object after database create failure",
            extra={
                "event": "media_upload_rollback_cleanup_failed",
                "media_asset_id": str(media_asset_id),
                "user_id": str(user_id),
                "storage_key": key.to_wire_value(),
                "phase": phase,
                "cause_type": type(cause).__name__,
            },
            exc_info=True,
        )
