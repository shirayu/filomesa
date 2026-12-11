"""Media asset value objects and finite contracts."""

from __future__ import annotations

import mimetypes
import unicodedata
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ByteSize


class MediaSource(StrEnum):
    UPLOAD = "upload"
    GENERATED = "generated"


class MediaPurpose(StrEnum):
    VISION = "vision"
    AUDIO = "audio"
    DOCUMENT = "document"


class MediaProcessingSource(StrEnum):
    RAW = "raw"
    CLIENT_RESIZED_BY_CANVAS = "client_resized_by_canvas"


class MediaAssetState(StrEnum):
    TEMPORARY = "temporary"
    PERSISTENT = "persistent"
    DELETING = "deleting"
    QUARANTINED = "quarantined"


class MediaVariantKind(StrEnum):
    ORIGINAL = "original"
    RESIZED = "resized"
    THUMBNAIL = "thumbnail"


class MediaRepresentation(StrEnum):
    PREVIEW = "preview"
    DISPLAY = "display"
    FULL = "full"
    DOWNLOAD = "download"


MIME_TO_DOWNLOAD_EXTENSION: dict[str, str] = {
    "image/avif": ".avif",
    "image/webp": ".webp",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/svg+xml": ".svg",
    "audio/mpeg": ".mp3",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/webm": ".webm",
    "application/pdf": ".pdf",
}


def derive_download_filename(original_filename: str | None, content_type: str) -> str:
    """Build a filename whose extension matches the delivered media type."""
    extension = MIME_TO_DOWNLOAD_EXTENSION.get(content_type)
    if extension is None:
        extension = mimetypes.guess_extension(content_type) or ""
    stem = Path(original_filename).stem if original_filename else "download"
    return f"{stem}{extension}"


def _normalize_original_filename(value: object) -> str:
    if not isinstance(value, str):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Original filename must be a string")
    basename = value.replace("\\", "/").rsplit("/", 1)[-1]
    normalized = unicodedata.normalize("NFC", basename)
    if normalized in {"", ".", ".."}:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Original filename must contain a basename")
    if len(normalized.encode("utf-8")) > 255:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Original filename exceeds 255 UTF-8 bytes")
    if any(ord(char) < 32 or ord(char) == 127 for char in normalized):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Original filename contains control characters")
    return normalized


OriginalFilename = Annotated[
    str,
    BeforeValidator(_normalize_original_filename),
    Field(description="Normalized original filename"),
]


class MediaAssetPartMetadata(BaseModel):
    """Asset-owned display metadata that message responses add to image/input-audio part references."""

    model_config = ConfigDict(frozen=True)

    filename: OriginalFilename | None
    original_size_bytes: ByteSize | None


class ImageProperties(BaseModel):
    model_config = ConfigDict(frozen=True)

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class AudioProperties(BaseModel):
    model_config = ConfigDict(frozen=True)

    duration_seconds: Annotated[float, Field(ge=0)]
    sample_rate_hz: Annotated[int, Field(gt=0)] | None = None
    channels: Annotated[int, Field(gt=0)] | None = None


def _validate_content_type(value: str) -> str:
    if not value or "/" not in value or any(ord(char) < 33 or ord(char) > 126 for char in value):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Invalid media content type")
    return value


MediaContentType = Annotated[
    str,
    AfterValidator(_validate_content_type),
    Field(max_length=255, description="Validated media MIME type"),
]
