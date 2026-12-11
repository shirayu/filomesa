"""Media use-case dependency providers."""

from fastapi import Depends, Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.presentation.dependencies.infrastructure_dependencies import get_unit_of_work
from filomesa.usecase.media.delete_media_asset import DeleteMediaAssetUseCase
from filomesa.usecase.media.delete_pending_media import DeletePendingMediaUseCase
from filomesa.usecase.media.get_media_content import GetMediaContentUseCase
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCase
from filomesa.usecase.media.inventory import (
    CleanupUserMediaUseCase,
    ListUserMediaUseCase,
)
from filomesa.usecase.media.upload_media import UploadMediaUseCase


def get_storage_service(request: Request) -> MediaStorageInterface:
    """Get the media storage service from app state."""
    return request.app.state.storage_service  # type: ignore[no-any-return]


def get_image_transformer(request: Request) -> ImageTransformerInterface:
    return request.app.state.image_transformer  # type: ignore[no-any-return]


def get_upload_media_usecase(
    request: Request,
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    image_transformer: ImageTransformerInterface = Depends(get_image_transformer),
) -> UploadMediaUseCase:
    return UploadMediaUseCase(storage, uow, image_transformer, request.app.state.audio_sanitizer)


def get_media_content_usecase(
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetMediaContentUseCase:
    return GetMediaContentUseCase(storage, uow)


def get_media_references_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetMediaReferencesUseCase:
    return GetMediaReferencesUseCase(uow)


def get_list_user_media_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ListUserMediaUseCase:
    return ListUserMediaUseCase(uow)


def get_delete_user_media_usecase(
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> DeleteMediaAssetUseCase:
    return DeleteMediaAssetUseCase(storage, uow)


def get_delete_pending_media_usecase(
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> DeletePendingMediaUseCase:
    return DeletePendingMediaUseCase(storage, uow)


def get_cleanup_user_media_usecase(
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> CleanupUserMediaUseCase:
    return CleanupUserMediaUseCase(storage, uow)
