"""Media persistence for ZIP chat imports."""

from __future__ import annotations

import io
from datetime import UTC, datetime

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import ImageProperties, MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId, generate_media_asset_id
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
)
from filomesa.domain.value_objects.media_constraints import AUDIO_MAX_BYTES, IMAGE_MAX_BYTES, MediaKeyBuilder
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.export.import_chat_archive import MediaImportSpec
from filomesa.usecase.media.upload_media_storage import put_storage_object


class ImportMediaPersister:
    """Store imported media and stage its persistent asset record."""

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

    async def persist(
        self,
        spec: MediaImportSpec,
        user_id: UserId,
        *,
        state: MediaAssetState,
        expires_at: datetime | None,
    ) -> tuple[MediaAssetId, str, list[MediaObjectKey]]:
        media_asset_id = generate_media_asset_id()
        stored_keys: list[MediaObjectKey] = []
        try:
            if spec.purpose is MediaPurpose.VISION:
                content_type, variants = await self._persist_image(spec, user_id, media_asset_id, stored_keys)
            else:
                content_type, variants = await self._persist_audio(spec, user_id, media_asset_id, stored_keys)

            asset = MediaAsset(
                id=media_asset_id,
                owner_user_id=user_id,
                source=MediaSource.UPLOAD,
                purpose=spec.purpose,
                processing_source=MediaProcessingSource.RAW,
                state=state,
                original_filename=spec.original_filename,
                source_size_bytes=len(spec.data),
                created_at=datetime.now(UTC),
                expires_at=expires_at,
                variants=variants,
            )
            await self._uow.media_asset_command.create(asset)
            return media_asset_id, content_type, stored_keys
        except BaseException as exc:
            await self.delete_stored_keys(stored_keys, cause=exc)
            raise

    async def _persist_image(
        self,
        spec: MediaImportSpec,
        user_id: UserId,
        media_asset_id: MediaAssetId,
        stored_keys: list[MediaObjectKey],
    ) -> tuple[str, list[MediaVariant]]:
        if len(spec.data) > IMAGE_MAX_BYTES:
            raise AppException(MediaErrorCode.FILE_TOO_LARGE, "Imported image exceeds the size limit")
        transformed = await self._image_transformer.transform(spec.data)
        variants: list[MediaVariant] = []
        for item in transformed:
            key = MediaKeyBuilder.asset(user_id, media_asset_id, item.kind.value, item.extension)
            await put_storage_object(
                storage=self._storage,
                key=key,
                data=io.BytesIO(item.data),
                content_type=item.content_type,
                filename=spec.original_filename,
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
                    image_properties=AssetImageProperties(
                        width=item.properties.width,
                        height=item.properties.height,
                    ),
                )
            )
        content_type = next(variant.content_type for variant in variants if variant.kind is MediaVariantKind.ORIGINAL)
        return content_type, variants

    async def _persist_audio(
        self,
        spec: MediaImportSpec,
        user_id: UserId,
        media_asset_id: MediaAssetId,
        stored_keys: list[MediaObjectKey],
    ) -> tuple[str, list[MediaVariant]]:
        if len(spec.data) > AUDIO_MAX_BYTES:
            raise AppException(MediaErrorCode.FILE_TOO_LARGE, "Imported audio exceeds the size limit")
        clean_data, content_type, extension, audio_properties = await self._audio_sanitizer.sanitize(
            spec.content_type, spec.data
        )
        if audio_properties is None:
            raise AppException(MediaErrorCode.MEDIA_INTEGRITY_ERROR, "Imported audio has no duration")
        key = MediaKeyBuilder.asset(user_id, media_asset_id, MediaVariantKind.ORIGINAL.value, extension)
        await put_storage_object(
            storage=self._storage,
            key=key,
            data=io.BytesIO(clean_data),
            content_type=content_type,
            filename=spec.original_filename,
            audio_properties=audio_properties,
        )
        stored_keys.append(key)
        variants = [
            MediaVariant(
                purpose=MediaPurpose.AUDIO,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=key,
                content_type=content_type,
                size_bytes=len(clean_data),
                audio_properties=AssetAudioProperties(duration_seconds=audio_properties.duration_seconds),
            )
        ]
        return content_type, variants

    async def delete_stored_keys(self, keys: list[MediaObjectKey], *, cause: BaseException) -> None:
        for key in keys:
            try:
                await self._storage.delete(key)
            except Exception:
                # Cleanup is best effort; the original import failure remains authoritative.
                continue
