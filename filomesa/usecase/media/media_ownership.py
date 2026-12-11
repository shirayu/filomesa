"""Shared ownership-verified media asset lookup for read paths."""

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState


async def get_owned_media_asset_for_read(
    uow: UnitOfWorkInterface,
    user_id: UserId,
    media_asset_id: MediaAssetId,
) -> MediaAsset:
    """Fetch a media asset the caller owns and confirm it is safe to read.

    Shared by GetMediaContentUseCase and ExportChatWithMediaUseCase so both
    read paths apply the same ownership check and lifecycle-state gate.
    """
    asset = await uow.media_asset_lock.get_by_id_for_update(user_id, media_asset_id)
    if asset is None:
        raise AppException(MediaErrorCode.UPLOAD_NOT_FOUND, "Media asset not found")
    if asset.state in {MediaAssetState.DELETING, MediaAssetState.QUARANTINED}:
        raise AppException(MediaErrorCode.MEDIA_INTEGRITY_ERROR, "Media asset is not available")
    return asset
