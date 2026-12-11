"""Logical media asset aggregate."""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, UserId, generate_media_asset_id
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaContentType,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
    OriginalFilename,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class MediaVariant(BaseModel):
    model_config = ConfigDict(frozen=True)

    purpose: MediaPurpose
    kind: MediaVariantKind
    storage_key: MediaObjectKey
    content_type: MediaContentType
    size_bytes: ByteSize
    image_properties: ImageProperties | None = None
    audio_properties: AudioProperties | None = None

    @model_validator(mode="after")
    def validate_purpose(self) -> Self:
        if self.purpose is MediaPurpose.VISION:
            self._validate_vision()
        if self.purpose is MediaPurpose.AUDIO:
            self._validate_audio()
        if self.purpose is MediaPurpose.DOCUMENT:
            self._validate_document()
        return self

    def _validate_vision(self) -> None:
        if self.image_properties is None or self.audio_properties is not None:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Vision variants require image properties only")

    def _validate_audio(self) -> None:
        if self.kind is not MediaVariantKind.ORIGINAL:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Audio assets support only the original variant")
        if self.audio_properties is None or self.image_properties is not None:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Audio variants require audio properties only")

    def _validate_document(self) -> None:
        if self.kind is not MediaVariantKind.ORIGINAL:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Document assets support only the original variant")
        if self.image_properties is not None or self.audio_properties is not None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Document variants cannot have image or audio properties",
            )

    def belongs_to_purpose(self, purpose: MediaPurpose) -> bool:
        """Return whether the variant belongs to the requested media purpose."""
        return self.purpose is purpose

    def is_preview_candidate(self) -> bool:
        """Return whether the variant may serve an image preview."""
        return self.purpose is MediaPurpose.VISION and self.kind in {
            MediaVariantKind.THUMBNAIL,
            MediaVariantKind.RESIZED,
            MediaVariantKind.ORIGINAL,
        }


class MediaAsset(BaseModel):
    id: MediaAssetId = Field(default_factory=generate_media_asset_id)
    owner_user_id: UserId
    source: MediaSource
    purpose: MediaPurpose
    processing_source: MediaProcessingSource
    state: MediaAssetState
    original_filename: OriginalFilename | None = None
    source_size_bytes: ByteSize | None = None
    created_at: datetime
    expires_at: datetime | None = None
    variants: list[MediaVariant]

    @model_validator(mode="after")
    def validate_aggregate(self) -> Self:
        kinds: set[MediaVariantKind] = set()
        for variant in self.variants:
            if variant.purpose is not self.purpose:
                raise ValueError("Variant purpose must match its asset")
            if variant.kind in kinds:
                raise ValueError("Variant kind must be unique within an asset")
            kinds.add(variant.kind)
        if MediaVariantKind.ORIGINAL not in kinds:
            raise ValueError("Media asset requires an original variant")
        if self.state is MediaAssetState.TEMPORARY and self.expires_at is None:
            raise ValueError("Temporary media asset requires an expiry")
        if self.state is not MediaAssetState.TEMPORARY and self.expires_at is not None:
            raise ValueError("Only temporary media assets may expire")
        return self

    def make_persistent(self) -> Self:
        self.state = MediaAssetState.PERSISTENT
        self.expires_at = None
        return self

    def claim_deletion(self) -> Self:
        if self.state not in {MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT}:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Media asset cannot be claimed for deletion")
        self.state = MediaAssetState.DELETING
        self.expires_at = None
        return self

    def quarantine(self) -> Self:
        self.state = MediaAssetState.QUARANTINED
        self.expires_at = None
        return self
