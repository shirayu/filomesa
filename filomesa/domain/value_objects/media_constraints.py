"""Media upload validation constraints."""

from __future__ import annotations

from enum import StrEnum
from typing import Final
from uuid import UUID

from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, MessageId, PartId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix


class UploadPurpose(StrEnum):
    VISION = "vision"
    AUDIO = "audio"


class ImageMimeType(StrEnum):
    PNG = "image/png"
    JPEG = "image/jpeg"
    WEBP = "image/webp"
    AVIF = "image/avif"


class AudioMimeType(StrEnum):
    WAV = "audio/wav"
    MPEG = "audio/mpeg"
    OGG = "audio/ogg"


IMAGE_MAX_BYTES: Final[int] = 20 * 1024 * 1024  # 20 MiB
IMAGE_TOTAL_MAX_BYTES: Final[int] = 15 * 1024 * 1024  # 15 MiB
IMAGE_MAX_PIXELS: Final[int] = 25_000_000  # server-side decode cap applied before variant generation
AUDIO_MAX_BYTES: Final[int] = 25 * 1024 * 1024  # 25 MiB (Whisper limit)
AUDIO_MIME_TO_PROVIDER_FORMAT: Final[dict[str, str]] = {
    AudioMimeType.WAV.value: "wav",
    AudioMimeType.MPEG.value: "mp3",
}

# Slack for multipart framing, form fields, and JSON around a file. It never raises a per-file entitlement.
HTTP_ENVELOPE_ALLOWANCE_BYTES: Final[int] = 1024 * 1024  # 1 MiB


# Body cap for every route that does not receive a file. It is independent of the file limits, so raising
# an import archive entitlement never raises the cap of a route that reads no file. It is an estimate, not a
# measured maximum: no schema bounds the message count of a chat save, and one message text is capped at 1 MiB
# by default, so 16 MiB admits roughly 16 maximum-size messages in one save. It is deliberately not derived from
# the admin-changeable message text setting, which would let a settings change move an unauthenticated limit.
DEFAULT_REQUEST_BODY_MAX_BYTES: Final[int] = 16 * 1024 * 1024  # 16 MiB


def upload_max_bytes(purpose: UploadPurpose) -> ByteSize:
    """Return the media upload file-size limit for a purpose."""
    return IMAGE_MAX_BYTES if purpose is UploadPurpose.VISION else AUDIO_MAX_BYTES


def request_body_max_bytes(import_archive_max_bytes: ByteSize) -> ByteSize:
    """Return the application HTTP body cap: the largest file limit plus the envelope allowance."""
    return max(import_archive_max_bytes, IMAGE_MAX_BYTES, AUDIO_MAX_BYTES) + HTTP_ENVELOPE_ALLOWANCE_BYTES


# Images at or above this size are delivered via the provider File API instead of inline base64.
INLINE_MEDIA_THRESHOLD_BYTES: Final[int] = 5 * 1024 * 1024  # 5 MiB

IMAGE_MAX_PER_MESSAGE: Final[int] = 5
AUDIO_MAX_PER_MESSAGE: Final[int] = 1


MIME_TO_EXT: Final[dict[str, str]] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/avif": "avif",
    "audio/wav": "wav",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
}


def ext_from_mime(mime_type: str) -> str:
    """Get file extension from MIME type.

    Raises:
        AppException: If the MIME type is unsupported.
    """
    from filomesa.domain.errors.codes import MediaErrorCode
    from filomesa.domain.errors.exceptions import AppException

    if mime_type not in MIME_TO_EXT:
        raise AppException(
            MediaErrorCode.UNSUPPORTED_MIME_TYPE,
            f"Unsupported MIME type: {mime_type}",
        )
    return MIME_TO_EXT[mime_type]


def audio_provider_format(mime_type: str) -> str:
    """Return the provider input format for a sendable audio MIME type."""
    from filomesa.domain.errors.codes import ValidationErrorCode
    from filomesa.domain.errors.exceptions import AppException

    provider_format = AUDIO_MIME_TO_PROVIDER_FORMAT.get(mime_type)
    if provider_format is None:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Audio MIME type '{mime_type}' cannot be sent to the provider.",
        )
    return provider_format


def extract_purpose_from_key(key: MediaObjectKey | str) -> str | None:
    """Extract upload purpose from pending media key.

    Expected pattern: media/{user_id}/pending/{purpose}/{upload_id}/{upload_id}.{variant}.{ext}
    """
    parts = MediaObjectKey.parse(key).split("/")
    if len(parts) >= 6 and parts[0] == "media" and parts[2] == "pending":
        return parts[3]
    return None


class MediaKeyBuilder:
    """Helper to build consistent media keys and prefixes."""

    WRITE_HEALTH_PROBE_PREFIX: Final[str] = "media/_health/write-probe/"

    @staticmethod
    # lint: primitive-type-exempt - local S3 write health probe key component
    def write_health_probe(probe_id: UUID) -> MediaObjectKey:
        """Build a key in the reserved write-health probe namespace."""
        return MediaObjectKey.parse(f"{MediaKeyBuilder.WRITE_HEALTH_PROBE_PREFIX}{probe_id}.txt")

    @staticmethod
    def asset(user_id: UserId, media_asset_id: MediaAssetId, variant: str, ext: str) -> MediaObjectKey:
        """Build an immutable logical media asset key."""
        return MediaObjectKey.parse(f"media/{user_id}/{media_asset_id}/{variant}.{ext}")

    @staticmethod
    def pending(
        user_id: UserId,
        purpose: UploadPurpose | str,
        # lint: primitive-type-exempt - upload token is a storage path component, not a shared entity identity
        upload_id: UUID | str,
        variant: str,
        ext: str,
    ) -> MediaObjectKey:
        """Build pending media key."""
        return MediaObjectKey.parse(f"media/{user_id}/pending/{purpose}/{upload_id}/{upload_id}.{variant}.{ext}")

    @staticmethod
    def pending_prefix(
        user_id: UserId,
        purpose: UploadPurpose | str,
        # lint: primitive-type-exempt - upload token is a storage path component, not a shared entity identity
        upload_id: UUID | str,
    ) -> MediaObjectPrefix:
        """Build pending media key prefix."""
        return MediaObjectPrefix.parse(f"media/{user_id}/pending/{purpose}/{upload_id}/")

    @staticmethod
    def message(user_id: UserId, message_id: MessageId, part_id: PartId, variant: str, ext: str) -> MediaObjectKey:
        """Build message media key."""
        return MediaObjectKey.parse(f"media/{user_id}/messages/{message_id}/{part_id}/{part_id}.{variant}.{ext}")

    @staticmethod
    def generated(user_id: UserId, message_id: MessageId, part_id: PartId, variant: str, ext: str) -> MediaObjectKey:
        """Build generated media key."""
        return MediaObjectKey.parse(f"media/{user_id}/generated/{message_id}/{part_id}/{part_id}.{variant}.{ext}")

    @staticmethod
    def message_prefix(user_id: UserId, message_id: MessageId, part_id: PartId | None = None) -> MediaObjectPrefix:
        """Build message media key prefix."""
        if part_id is not None:
            return MediaObjectPrefix.parse(f"media/{user_id}/messages/{message_id}/{part_id}/")
        return MediaObjectPrefix.parse(f"media/{user_id}/messages/{message_id}/")

    @staticmethod
    def generated_prefix(user_id: UserId, message_id: MessageId, part_id: PartId | None = None) -> MediaObjectPrefix:
        """Build generated media key prefix."""
        if part_id is not None:
            return MediaObjectPrefix.parse(f"media/{user_id}/generated/{message_id}/{part_id}/")
        return MediaObjectPrefix.parse(f"media/{user_id}/generated/{message_id}/")

    @staticmethod
    def user_prefix(user_id: UserId) -> MediaObjectPrefix:
        """Build user media prefix."""
        return MediaObjectPrefix.parse(f"media/{user_id}/")

    @staticmethod
    def system_prefix() -> MediaObjectPrefix:
        """Build the root media prefix used for system-wide maintenance scans."""
        return MediaObjectPrefix.parse("media/")
