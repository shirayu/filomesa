"""Media storage domain service interface."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import BinaryIO, Protocol

from pydantic import BaseModel, ConfigDict, field_validator

from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix


class StorageContractModel(BaseModel):
    """Base model for storage contract DTOs."""

    model_config = ConfigDict(frozen=True)


class BlobAttributes(StorageContractModel):
    """Storage object attributes common to all media types."""

    original_filename: str | None = None


class ImageProperties(StorageContractModel):
    """Image-specific storage object properties."""

    width: int
    height: int


class AudioProperties(StorageContractModel):
    """Audio-specific storage object properties."""

    duration_seconds: float


class MediaObjectInfo(StorageContractModel):
    """A listed storage object and its typed attributes."""

    key: MediaObjectKey
    size_bytes: ByteSize
    last_modified: datetime
    content_type: str | None
    attributes: BlobAttributes
    image_properties: ImageProperties | None = None
    audio_properties: AudioProperties | None = None


class MediaObjectPage(StorageContractModel):
    """A page of storage objects."""

    items: tuple[MediaObjectInfo, ...]
    next_cursor: str | None


class MediaStatus(StrEnum):
    """Media inventory status contract."""

    HEALTHY = "healthy"
    MISSING_STORAGE = "missing_storage"
    ORPHANED_STORAGE = "orphaned_storage"
    PENDING = "pending"


class StorageWriteHealthStatus(StrEnum):
    """Result of an explicit object write/delete capability probe."""

    OK = "OK"
    WRITE_FAILED = "WRITE_FAILED"
    DELETE_FAILED = "DELETE_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class StorageWriteHealthResult(StorageContractModel):
    """Safe, closed result returned by a storage write-health probe."""

    status: StorageWriteHealthStatus
    probe_key: MediaObjectKey | None = None
    provider_error_code: str | None = None
    cause_type: str | None = None

    @field_validator("provider_error_code", "cause_type", mode="before")
    @classmethod
    def validate_safe_provider_value(cls, value: object) -> str | None:
        return cls._safe_provider_value(value)

    @staticmethod
    def _safe_provider_value(value: object) -> str | None:
        if not isinstance(value, str) or not 1 <= len(value) <= 64:
            return None
        if not all(character.isascii() and (character.isalnum() or character in "_.-") for character in value):
            return None
        return value

    @classmethod
    def from_failure(
        cls,
        status: StorageWriteHealthStatus,
        *,
        probe_key: MediaObjectKey | None,
        provider_error_code: object,
        cause_type: object,
    ) -> StorageWriteHealthResult:
        """Build a result while dropping unsafe provider-derived strings."""
        return cls(
            status=status,
            probe_key=probe_key,
            provider_error_code=cls._safe_provider_value(provider_error_code),
            cause_type=cls._safe_provider_value(cause_type),
        )


class MediaStorageInterface(Protocol):
    """Interface for S3-compatible object storage operations."""

    async def put(
        self,
        key: MediaObjectKey,
        data: BinaryIO,
        content_type: str,
        *,
        attributes: BlobAttributes,
        image_properties: ImageProperties | None = None,
        audio_properties: AudioProperties | None = None,
    ) -> None:
        """Upload an object.

        Args:
            key: Storage key (path within bucket).
            data: Binary stream to upload.
            content_type: MIME type of the object.
            attributes: Storage object attributes.
            image_properties: Image-specific properties, when applicable.
            audio_properties: Audio-specific properties, when applicable.
        """
        ...  # pragma: no cover

    async def list_objects(
        self, prefix: MediaObjectPrefix | None = None, *, limit: int = 100, cursor: str | None = None
    ) -> MediaObjectPage:
        """List objects under a prefix using backend-native pagination."""
        ...  # pragma: no cover

    async def get(self, key: MediaObjectKey) -> bytes:
        """Download an object as bytes.

        Used for provider payload conversion that requires inline media data.
        """
        ...  # pragma: no cover

    async def get_url(self, key: MediaObjectKey, expires_in: DurationSeconds | None = None) -> str:
        """Return a presigned (or public) URL for the given key.

        Args:
            key: Storage key.
            expires_in: URL validity in seconds. None uses the backend default.

        Returns:
            URL string.
        """
        ...  # pragma: no cover

    async def move(self, src_key: MediaObjectKey, dst_key: MediaObjectKey) -> None:
        """Move an object from src_key to dst_key (copy + delete).

        Used to promote a pending/ upload to its permanent message_id/ location.
        Note: S3 CopyObject uses `MetadataDirective: COPY` by default, which
        preserves the original ContentType and user metadata. Lifecycle tags
        must be recomputed for the destination key.
        """
        ...  # pragma: no cover

    async def move_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        """Move all objects matching src_prefix to dst_prefix.

        Used to promote all uploaded variants under a pending prefix (e.g. original and resized)
        to their permanent messages location.
        Note: S3 CopyObject uses `MetadataDirective: COPY` by default, which
        preserves the original ContentType and user metadata. Lifecycle tags
        must be recomputed for the destination key.
        """
        ...  # pragma: no cover

    async def copy_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        """Copy all objects matching src_prefix to dst_prefix.

        Used when branching (editing/regenerating messages) to duplicate
        associated media so they don't break when the old message is deleted.
        Note: S3 CopyObject uses `MetadataDirective: COPY` by default, which
        preserves the original ContentType and user metadata. Lifecycle tags
        must be recomputed for the destination key.
        """
        ...  # pragma: no cover

    async def delete(self, key: MediaObjectKey) -> None:
        """Delete a single object."""
        ...  # pragma: no cover

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        """Delete all objects whose key starts with prefix."""
        ...  # pragma: no cover

    async def check_health(self) -> bool:
        """Verify storage connectivity and bucket accessibility."""
        ...  # pragma: no cover

    async def check_write_health(self) -> StorageWriteHealthResult:
        """Explicitly verify object write and delete permissions."""
        ...  # pragma: no cover
