"""Internal helpers for S3StorageService — not part of the public API."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from pydantic import TypeAdapter

from filomesa.domain.services.media_storage import AudioProperties, BlobAttributes, ImageProperties

_PENDING_LIFECYCLE_TAG_KEY = "filomesa-media-lifecycle"
_PENDING_LIFECYCLE_TAG_VALUE = "pending"
_METADATA_ADAPTER: TypeAdapter[dict[Any, Any]] = TypeAdapter(dict[Any, Any])


def encode_storage_metadata(
    attributes: BlobAttributes,
    *,
    image_properties: ImageProperties | None,
    audio_properties: AudioProperties | None,
) -> dict[str, str]:
    metadata: dict[str, str] = {}
    _ = attributes
    if image_properties is not None:
        metadata["image-width"] = str(image_properties.width)
        metadata["image-height"] = str(image_properties.height)
    if audio_properties is not None:
        metadata["audio-duration-seconds"] = str(audio_properties.duration_seconds)
    return metadata


def decode_storage_metadata(
    metadata: Any,
) -> tuple[BlobAttributes, ImageProperties | None, AudioProperties | None]:
    normalized: dict[str, str] = (
        {str(k).lower(): str(v) for k, v in _METADATA_ADAPTER.validate_python(metadata).items()}
        if isinstance(metadata, dict)
        else {}
    )
    attributes = BlobAttributes()
    image_properties = None
    if "image-width" in normalized and "image-height" in normalized:
        image_properties = ImageProperties(width=int(normalized["image-width"]), height=int(normalized["image-height"]))
    audio_properties = None
    if "audio-duration-seconds" in normalized:
        audio_properties = AudioProperties(duration_seconds=float(normalized["audio-duration-seconds"]))
    return attributes, image_properties, audio_properties


def copy_object_kwargs(bucket: str, src_key: str, dst_key: str) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "Bucket": bucket,
        "CopySource": {"Bucket": bucket, "Key": src_key},
        "Key": dst_key,
        "MetadataDirective": "COPY",
        "TaggingDirective": "REPLACE",
    }
    tagging = object_tagging_for_key(dst_key)
    if tagging is not None:
        kwargs["Tagging"] = tagging
    return kwargs


def object_tagging_for_key(key: str) -> str | None:
    parts = key.split("/")
    if len(parts) >= 3 and parts[0] == "media" and parts[2] == "pending":
        return f"{_PENDING_LIFECYCLE_TAG_KEY}={_PENDING_LIFECYCLE_TAG_VALUE}"
    return None


async def paginate_prefix(s3: Any, bucket: str, prefix: str) -> AsyncGenerator[Any]:
    paginator = s3.get_paginator("list_objects_v2")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
    async for page in paginator.paginate(Bucket=bucket, Prefix=prefix):  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
        yield page


def coerce_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return datetime.fromtimestamp(0, tz=UTC)


def coerce_str(value: Any) -> str | None:
    return value if isinstance(value, str) else None
