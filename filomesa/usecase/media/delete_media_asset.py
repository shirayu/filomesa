"""Delete an unreferenced logical media asset."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId


class DeleteMediaAssetResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    media_asset_id: MediaAssetId


class DeleteMediaAssetUseCase:
    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow

    async def execute(
        self,
        *,
        user_id: UserId,
        media_asset_id: MediaAssetId,
        temporary_only: bool = False,
    ) -> DeleteMediaAssetResult:
        async with self._uow:
            keys = await self._uow.media_asset_cleanup.claim_owned_asset(
                user_id,
                media_asset_id,
                temporary_only=temporary_only,
            )
            if keys is None:
                raise AppException(MediaErrorCode.UPLOAD_NOT_FOUND, "Media asset not found")
            await self._uow.commit()
        from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db

        await delete_claimed_assets_storage_and_db(
            self._uow,
            self._storage,
            [(media_asset_id, keys)],
        )
        return DeleteMediaAssetResult(media_asset_id=media_asset_id)
