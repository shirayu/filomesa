"""Use case: upload a media file as a temporary media asset."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import BinaryIO

from pydantic import TypeAdapter

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface, TransformedImageVariant
from filomesa.domain.services.media_storage import ImageProperties, MediaStorageInterface
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    MediaAssetId,
    UserId,
    format_byte_size,
    generate_media_asset_id,
)
from filomesa.domain.value_objects.media_asset import (
    AudioProperties as AssetAudioProperties,
)
from filomesa.domain.value_objects.media_asset import (
    ImageProperties as AssetImageProperties,
)
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
    OriginalFilename,
)
from filomesa.domain.value_objects.media_constraints import (
    AudioMimeType,
    ImageMimeType,
    MediaKeyBuilder,
    UploadPurpose,
    upload_max_bytes,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.upload_media_storage import delete_after_failed_db_create, put_storage_object

_ORIGINAL_FILENAME_ADAPTER: TypeAdapter[OriginalFilename] = TypeAdapter(OriginalFilename)


class MediaUploadResult:
    """Result of a successful media upload."""

    __slots__ = (
        "content_type",
        "expires_at",
        "media_asset_id",
        "original_variant_size_bytes",
        "processing_source",
        "source_size_bytes",
    )

    def __init__(
        self,
        *,
        media_asset_id: MediaAssetId,
        expires_at: datetime,
        content_type: str,
        source_size_bytes: ByteSize,
        original_variant_size_bytes: ByteSize,
        processing_source: MediaProcessingSource,
    ) -> None:
        self.media_asset_id = media_asset_id
        self.expires_at = expires_at
        self.content_type = content_type
        self.source_size_bytes = source_size_bytes
        self.original_variant_size_bytes = original_variant_size_bytes
        self.processing_source = processing_source


class UploadMediaUseCase:
    """Upload a media file under its asset key and create a temporary MediaAsset."""

    def __init__(
        self,
        storage: MediaStorageInterface,
        uow: UnitOfWorkInterface,
        image_transformer: ImageTransformerInterface,
        audio_sanitizer: AudioSanitizerInterface,
    ) -> None:
        self._storage = storage
        self._uow = uow
        self._image_transformer = image_transformer
        self._audio_sanitizer = audio_sanitizer

    async def execute(
        self,
        user_id: UserId,
        purpose: UploadPurpose,
        content_type: str,
        source_size_bytes: ByteSize,
        data: BinaryIO,
        filename: OriginalFilename,
        expires_at: datetime | None = None,
        processing_source: MediaProcessingSource = MediaProcessingSource.RAW,
    ) -> MediaUploadResult:
        self._validate(purpose, content_type, source_size_bytes)
        validated_filename: OriginalFilename = _ORIGINAL_FILENAME_ADAPTER.validate_python(filename)
        effective_expires_at = expires_at or datetime.now(UTC) + timedelta(
            hours=MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS
        )

        media_asset_id = generate_media_asset_id()

        if purpose is UploadPurpose.VISION:
            transformed = await self._image_transformer.transform(data.read())
            return await self._persist_image_asset(
                user_id=user_id,
                media_asset_id=media_asset_id,
                filename=validated_filename,
                source_size_bytes=source_size_bytes,
                expires_at=effective_expires_at,
                transformed=transformed,
                processing_source=processing_source,
            )

        # Validate and clean audio content
        clean_data, final_content_type, final_ext, audio_properties = await self._audio_sanitizer.sanitize(
            content_type, data.read()
        )
        image_properties = None

        key = MediaKeyBuilder.asset(
            user_id=user_id,
            media_asset_id=media_asset_id,
            variant="original",
            ext=final_ext,
        )

        await put_storage_object(
            storage=self._storage,
            key=key,
            data=io.BytesIO(clean_data),
            content_type=final_content_type,
            filename=validated_filename,
            image_properties=image_properties,
            audio_properties=audio_properties,
        )
        media_purpose = MediaPurpose(purpose.value)
        variant = MediaVariant(
            purpose=media_purpose,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=key,
            content_type=final_content_type,
            size_bytes=len(clean_data),
            image_properties=(
                AssetImageProperties(width=image_properties.width, height=image_properties.height)
                if image_properties
                else None
            ),
            audio_properties=(
                AssetAudioProperties(duration_seconds=audio_properties.duration_seconds) if audio_properties else None
            ),
        )
        asset = MediaAsset(
            id=media_asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=media_purpose,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.TEMPORARY,
            original_filename=validated_filename,
            source_size_bytes=source_size_bytes,
            created_at=datetime.now(UTC),
            expires_at=effective_expires_at,
            variants=[variant],
        )
        try:
            async with self._uow:
                await self._uow.media_asset_command.create(asset)
                await self._uow.commit()
        except Exception as exc:
            await delete_after_failed_db_create(
                storage=self._storage,
                key=key,
                user_id=user_id,
                media_asset_id=media_asset_id,
                phase="audio_db_create",
                cause=exc,
            )
            raise
        return MediaUploadResult(
            media_asset_id=media_asset_id,
            expires_at=effective_expires_at,
            content_type=final_content_type,
            source_size_bytes=source_size_bytes,
            original_variant_size_bytes=len(clean_data),
            processing_source=MediaProcessingSource.RAW,
        )

    async def _persist_image_asset(
        self,
        *,
        user_id: UserId,
        media_asset_id: MediaAssetId,
        filename: str,
        source_size_bytes: ByteSize,
        expires_at: datetime,
        transformed: tuple[TransformedImageVariant, ...],
        processing_source: MediaProcessingSource,
    ) -> MediaUploadResult:
        stored_keys: list[MediaObjectKey] = []
        variants: list[MediaVariant] = []
        try:
            for item in transformed:
                key = MediaKeyBuilder.asset(user_id, media_asset_id, item.kind.value, item.extension)
                await put_storage_object(
                    storage=self._storage,
                    key=key,
                    data=io.BytesIO(item.data),
                    content_type=item.content_type,
                    filename=filename,
                    image_properties=ImageProperties(width=item.properties.width, height=item.properties.height),
                )
                stored_keys.append(key)
                variants.append(
                    MediaVariant(
                        purpose=MediaPurpose.VISION,
                        kind=item.kind,
                        storage_key=key,
                        content_type=item.content_type,
                        size_bytes=len(item.data),
                        image_properties=item.properties,
                    )
                )
            asset = MediaAsset(
                id=media_asset_id,
                owner_user_id=user_id,
                source=MediaSource.UPLOAD,
                purpose=MediaPurpose.VISION,
                processing_source=processing_source,
                state=MediaAssetState.TEMPORARY,
                original_filename=filename,
                source_size_bytes=source_size_bytes,
                created_at=datetime.now(UTC),
                expires_at=expires_at,
                variants=variants,
            )
            async with self._uow:
                await self._uow.media_asset_command.create(asset)
                await self._uow.commit()
        except Exception as exc:
            for key in stored_keys:
                await delete_after_failed_db_create(
                    storage=self._storage,
                    key=key,
                    user_id=user_id,
                    media_asset_id=media_asset_id,
                    phase="image_db_create",
                    cause=exc,
                )
            raise
        original = next(item for item in transformed if item.kind is MediaVariantKind.ORIGINAL)
        return MediaUploadResult(
            media_asset_id=media_asset_id,
            expires_at=expires_at,
            content_type=original.content_type,
            source_size_bytes=source_size_bytes,
            original_variant_size_bytes=len(original.data),
            processing_source=processing_source,
        )

    @staticmethod
    def _validate(purpose: UploadPurpose, content_type: str, source_size_bytes: ByteSize) -> None:
        if purpose == UploadPurpose.VISION:
            if content_type not in {m.value for m in ImageMimeType}:
                raise AppException(
                    MediaErrorCode.UNSUPPORTED_MIME_TYPE,
                    f"Unsupported image MIME type: {content_type}",
                )
            if source_size_bytes > upload_max_bytes(purpose):
                raise AppException(
                    MediaErrorCode.FILE_TOO_LARGE, f"Image exceeds {format_byte_size(upload_max_bytes(purpose))} limit"
                )
        elif purpose == UploadPurpose.AUDIO:
            if content_type not in {m.value for m in AudioMimeType}:
                raise AppException(
                    MediaErrorCode.UNSUPPORTED_MIME_TYPE,
                    f"Unsupported audio MIME type: {content_type}",
                )
            if source_size_bytes > upload_max_bytes(purpose):
                raise AppException(
                    MediaErrorCode.FILE_TOO_LARGE, f"Audio exceeds {format_byte_size(upload_max_bytes(purpose))} limit"
                )
        else:
            raise AppException(MediaErrorCode.INVALID_PURPOSE, f"Unknown upload purpose: {purpose}")
