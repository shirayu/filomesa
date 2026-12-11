"""Best-effort batch cleanup for temporary media assets."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class DeletePendingMediaResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    deleted_asset_ids: tuple[MediaAssetId, ...]


class DeletePendingMediaUseCase:
    """Delete temporary media assets as idempotent best-effort cleanup.

    Missing, duplicated, in-use, and other-user asset IDs are skipped. Only
    claimed temporary assets are deleted, and only actually deleted asset IDs are
    returned.
    """

    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow

    async def execute(
        self,
        *,
        user_id: UserId,
        media_asset_ids: list[MediaAssetId],
    ) -> DeletePendingMediaResult:
        claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]] = []
        seen: set[MediaAssetId] = set()
        async with self._uow:
            for media_asset_id in media_asset_ids:
                if media_asset_id in seen:
                    continue
                seen.add(media_asset_id)
                keys = await self._uow.media_asset_cleanup.claim_owned_asset(
                    user_id,
                    media_asset_id,
                    temporary_only=True,
                )
                if keys is not None:
                    claimed.append((media_asset_id, keys))
            await self._uow.commit()

        from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db_with_ids

        # lint: primitive-type-exempt - typed MediaAssetId list returned by cleanup helper
        deleted_asset_ids, _ = await delete_claimed_assets_storage_and_db_with_ids(self._uow, self._storage, claimed)
        return DeletePendingMediaResult(deleted_asset_ids=tuple(deleted_asset_ids))
