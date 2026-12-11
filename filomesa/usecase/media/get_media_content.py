"""Resolve and read authenticated media content."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_representation import select_media_variant
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import (
    MediaRepresentation,
    derive_download_filename,
)
from filomesa.usecase.media.media_ownership import get_owned_media_asset_for_read


class MediaContentResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: bytes
    content_type: str
    size_bytes: ByteSize
    original_filename: str | None
    download_filename: str


class GetMediaContentUseCase:
    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow

    async def execute(
        self,
        *,
        user_id: UserId,
        media_asset_id: MediaAssetId,
        representation: MediaRepresentation,
    ) -> MediaContentResult:
        async with self._uow:
            asset = await get_owned_media_asset_for_read(self._uow, user_id, media_asset_id)
            variant = select_media_variant(asset, representation)
            try:
                data = await self._storage.get(variant.storage_key)
            except (KeyError, FileNotFoundError) as exc:
                raise AppException(MediaErrorCode.MEDIA_INTEGRITY_ERROR, "Media object is missing") from exc
            return MediaContentResult(
                data=data,
                content_type=variant.content_type,
                size_bytes=len(data),
                original_filename=asset.original_filename,
                download_filename=derive_download_filename(
                    asset.original_filename,
                    variant.content_type,
                ),
            )
