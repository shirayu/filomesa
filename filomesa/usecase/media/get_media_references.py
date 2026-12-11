"""Get the chat sessions/messages that reference one media asset."""

from datetime import datetime

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.common.types import UseCaseResponse


class MediaReferenceItem(UseCaseResponse):
    """A single chat message that references a media asset."""

    session_id: SessionId
    session_title: str | None
    message_id: MessageId
    message_role: MessageRole
    created_at: datetime


class GetMediaReferencesUseCaseResponse(UseCaseResponse):
    """Listed references for one media asset."""

    items: tuple[MediaReferenceItem, ...]


class GetMediaReferencesUseCase:
    """Return the chat sessions/messages that reference one media asset."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(
        self,
        *,
        user_id: UserId,
        media_asset_id: MediaAssetId,
    ) -> GetMediaReferencesUseCaseResponse:
        async with self._uow:
            asset = await self._uow.media_asset.get_by_id(user_id, media_asset_id)
            if asset is None:
                raise AppException(MediaErrorCode.UPLOAD_NOT_FOUND, "Media asset not found")
            references = await self._uow.media_reference_query.find_media_references(user_id, media_asset_id)
        return GetMediaReferencesUseCaseResponse(
            items=tuple(
                MediaReferenceItem(
                    session_id=reference.session_id,
                    session_title=reference.session_title,
                    message_id=reference.message_id,
                    message_role=reference.message_role,
                    created_at=reference.created_at,
                )
                for reference in references
            )
        )
