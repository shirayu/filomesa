"""Use case for exporting a portable chat document with its media bytes.

Collects the media referenced by ImagePart/InputAudioPart/OutputAudioPart/
DocumentPart across a session's messages, resolves each through the same
ownership check used by GetMediaContentUseCase, and returns metadata plus raw
bytes. Building the ZIP archive itself is a presentation-layer concern (see
filomesa/presentation/api/chat_export.py) so this use case stays within the
"metadata + bytes" responsibility fixed by 01-01.md.
"""

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_representation import select_media_variant
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.content_part import (
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
)
from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, MessageId, SessionId, UserId
from filomesa.domain.value_objects.media_asset import MediaRepresentation, derive_download_filename
from filomesa.usecase.chat.get_chat_history import (
    GetChatHistoryUseCase,
    GetChatHistoryUseCaseRequest,
    GetChatHistoryUseCaseResponse,
)
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.media.media_ownership import get_owned_media_asset_for_read

_MEDIA_EXPORT_DIR = "media"


class ExportedMediaItem(UseCaseResponse):
    """A single media asset's bytes, resolved and ready to embed in the ZIP archive."""

    media_asset_id: MediaAssetId
    relative_path: str
    content_type: str
    data: bytes
    size_bytes: ByteSize


class ExportChatWithMediaUseCaseRequest(UseCaseRequest):
    """Request for exporting a chat session's portable document with media."""

    session_id: SessionId
    user_id: UserId
    max_media_total_bytes: ByteSize
    offset: int = 0
    limit: int | None = None
    order: str = "asc"
    active_message_id: MessageId | None = None


class ExportChatWithMediaUseCaseResponse(UseCaseResponse):
    """Portable document data plus resolved media bytes for ZIP assembly."""

    history: GetChatHistoryUseCaseResponse
    media_items: list[ExportedMediaItem]
    skipped_media_asset_ids: list[MediaAssetId]


def media_relative_path(media_asset_id: MediaAssetId, original_filename: str | None, content_type: str) -> str:
    filename = derive_download_filename(original_filename, content_type)
    return f"{_MEDIA_EXPORT_DIR}/{media_asset_id}_{filename}"


def _collect_media_asset_ids(messages: list[ChatMessage]) -> list[MediaAssetId]:
    seen: set[MediaAssetId] = set()
    ordered: list[MediaAssetId] = []
    for message in messages:
        for part in message.parts:
            if not isinstance(part, (ImagePart, InputAudioPart, OutputAudioPart, DocumentPart)):
                continue
            if part.media_asset_id in seen:
                continue
            seen.add(part.media_asset_id)
            ordered.append(part.media_asset_id)
    return ordered


class ExportChatWithMediaUseCase:
    """Resolve a session's portable document together with its referenced media bytes.

    Media assets owned by other users can never appear here: media_asset_id
    values are only collected from messages GetChatHistoryUseCase already
    scoped to the requesting user's own session, and
    get_owned_media_asset_for_read re-verifies ownership per asset.
    """

    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow
        self._history_usecase = GetChatHistoryUseCase(uow)

    async def execute(self, request: ExportChatWithMediaUseCaseRequest) -> ExportChatWithMediaUseCaseResponse:
        history = await self._history_usecase.execute(
            GetChatHistoryUseCaseRequest(
                session_id=request.session_id,
                user_id=request.user_id,
                offset=request.offset,
                limit=request.limit,
                order=request.order,
                active_message_id=request.active_message_id,
            )
        )

        media_asset_ids = _collect_media_asset_ids(history.messages)

        media_items: list[ExportedMediaItem] = []
        skipped_media_asset_ids: list[MediaAssetId] = []
        total_bytes = 0
        for media_asset_id in media_asset_ids:
            async with self._uow:
                # Ownership/lifecycle failures must propagate: they signal a
                # session referencing media the caller cannot access, not a
                # skippable content gap.
                asset = await get_owned_media_asset_for_read(self._uow, request.user_id, media_asset_id)
                try:
                    variant = select_media_variant(asset, MediaRepresentation.FULL)
                    data = await self._storage.get(variant.storage_key)
                except AppException, KeyError, FileNotFoundError:
                    skipped_media_asset_ids.append(media_asset_id)
                    continue

            if total_bytes + len(data) > request.max_media_total_bytes:
                skipped_media_asset_ids.append(media_asset_id)
                continue

            total_bytes += len(data)
            media_items.append(
                ExportedMediaItem(
                    media_asset_id=media_asset_id,
                    relative_path=media_relative_path(media_asset_id, asset.original_filename, variant.content_type),
                    content_type=variant.content_type,
                    data=data,
                    size_bytes=len(data),
                )
            )

        return ExportChatWithMediaUseCaseResponse(
            history=history,
            media_items=media_items,
            skipped_media_asset_ids=skipped_media_asset_ids,
        )
