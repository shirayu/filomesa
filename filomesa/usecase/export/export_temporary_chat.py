"""Use case for exporting an unpersisted tempchat snapshot as a portable document.

Mirrors ExportChatWithMediaUseCase's media resolution shape but never reads
persisted session/message history: the request already carries the full
active-path message snapshot (see presentation/schemas/requests/export.py),
and this use case only assigns a synthetic transient session/user identity
plus resolves referenced media, per 01-01.md's fixed contract and media
failure matrix. Read-only: only lock-scoped reads inside `async with
self._uow:` blocks, never a commit.
"""

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_representation import select_media_variant
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
)
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    MediaAssetId,
    UserId,
    generate_session_id,
)
from filomesa.domain.value_objects.media_asset import (
    MediaAssetPartMetadata,
    MediaAssetState,
    MediaPurpose,
    MediaRepresentation,
)
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, referenced_part_asset_ids
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.export.export_chat_with_media import ExportedMediaItem, media_relative_path
from filomesa.usecase.media.media_ownership import get_owned_media_asset_for_read

_UNTITLED_SESSION_TITLE = "Untitled Chat"

_PART_PURPOSE_BY_TYPE: dict[type[ContentPart], MediaPurpose] = {
    ImagePart: MediaPurpose.VISION,
    InputAudioPart: MediaPurpose.AUDIO,
    OutputAudioPart: MediaPurpose.AUDIO,
    DocumentPart: MediaPurpose.DOCUMENT,
}

_BYTES_EXPORTABLE_PART_TYPES: tuple[type[ContentPart], ...] = (ImagePart, InputAudioPart)


class ExportTemporaryChatUseCaseRequest(UseCaseRequest):
    """Request for exporting an unpersisted tempchat snapshot."""

    user_id: UserId
    session_title: str | None
    messages: list[ChatMessage]
    include_media: bool
    max_media_total_bytes: ByteSize


class ExportTemporaryChatUseCaseResponse(UseCaseResponse):
    """Synthetic document data plus resolved media bytes for response assembly."""

    exported_at: datetime
    session: ChatSession
    messages: list[ChatMessage]
    media_items: list[ExportedMediaItem]
    skipped_media_asset_ids: list[MediaAssetId]
    media_part_metadata: MediaPartMetadataMap


def _media_bearing_parts(messages: list[ChatMessage]) -> list[tuple[MediaAssetId, ContentPart]]:
    """Collect (asset_id, part) pairs for every media-bearing part, preserving duplicates.

    Unlike ExportChatWithMediaUseCase's _collect_media_asset_ids, this keeps every
    occurrence (not just first-seen) so callers can apply the include_media=true
    "OutputAudioPart/DocumentPart always skip" rule per part, while still deduping
    the underlying asset lookup and ZIP member by asset id.
    """
    pairs: list[tuple[MediaAssetId, ContentPart]] = []
    for message in messages:
        for part in message.parts:
            if isinstance(part, (ImagePart, InputAudioPart, OutputAudioPart, DocumentPart)):
                pairs.append((part.media_asset_id, part))
    return pairs


def _part_metadata_from_resolved_assets(
    messages: list[ChatMessage], resolved_assets: dict[MediaAssetId, MediaAsset]
) -> MediaPartMetadataMap:
    """Reuse the owner-checked asset lookups of this export instead of querying again."""
    return {
        asset_id: MediaAssetPartMetadata(
            filename=resolved_assets[asset_id].original_filename,
            original_size_bytes=resolved_assets[asset_id].source_size_bytes,
        )
        for asset_id in referenced_part_asset_ids(messages)
    }


def _validate_part_asset_compatibility(part: ContentPart, asset: MediaAsset) -> None:
    expected_purpose = _PART_PURPOSE_BY_TYPE.get(type(part))
    if expected_purpose is not None and asset.purpose is not expected_purpose:
        raise AppException(
            MediaErrorCode.INVALID_PURPOSE,
            "Media asset purpose does not match the referencing part type",
        )


def _build_synthetic_session(request: ExportTemporaryChatUseCaseRequest, now: datetime) -> ChatSession:
    return ChatSession(
        id=generate_session_id(),
        user_id=request.user_id,
        title=request.session_title or _UNTITLED_SESSION_TITLE,
        created_at=now,
        last_activity=now,
        revision=1,
    )


def _stamp_synthetic_message_identity(
    messages: list[ChatMessage], session: ChatSession, user_id: UserId
) -> list[ChatMessage]:
    return [message.model_copy(update={"session_id": session.id, "user_id": user_id}) for message in messages]


class _MediaResolutionState(BaseModel):
    """Mutable accumulator for one execute() call's media resolution pass."""

    media_items: list[ExportedMediaItem] = Field(default_factory=list[ExportedMediaItem])
    skipped_media_asset_ids: list[MediaAssetId] = Field(default_factory=list[MediaAssetId])
    resolved_assets: dict[MediaAssetId, MediaAsset] = Field(default_factory=dict[MediaAssetId, MediaAsset])
    expired_asset_ids: set[MediaAssetId] = Field(default_factory=set[MediaAssetId])
    total_bytes: int = 0

    def mark_skipped(self, media_asset_id: MediaAssetId) -> None:
        # Every skip reason here is deduped by asset id, matching the
        # "duplicate asset reference" row's +0-per-repeat rule.
        if media_asset_id not in self.skipped_media_asset_ids:
            self.skipped_media_asset_ids.append(media_asset_id)

    def has_member(self, media_asset_id: MediaAssetId) -> bool:
        return any(item.media_asset_id == media_asset_id for item in self.media_items)


class ExportTemporaryChatUseCase:
    """Resolve a transient tempchat document plus (optionally) its referenced media bytes."""

    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow

    async def execute(self, request: ExportTemporaryChatUseCaseRequest) -> ExportTemporaryChatUseCaseResponse:
        now = datetime.now(UTC)
        session = _build_synthetic_session(request, now)
        messages = _stamp_synthetic_message_identity(request.messages, session, request.user_id)

        state = _MediaResolutionState()
        for media_asset_id, part in _media_bearing_parts(messages):
            asset = await self._resolve_asset(request, state, media_asset_id, part)
            if request.include_media:
                await self._resolve_bytes(request, state, media_asset_id, part, asset)

        return ExportTemporaryChatUseCaseResponse(
            exported_at=now,
            session=session,
            messages=messages,
            media_items=state.media_items,
            skipped_media_asset_ids=state.skipped_media_asset_ids,
            media_part_metadata=_part_metadata_from_resolved_assets(messages, state.resolved_assets),
        )

    async def _resolve_asset(
        self,
        request: ExportTemporaryChatUseCaseRequest,
        state: _MediaResolutionState,
        media_asset_id: MediaAssetId,
        part: ContentPart,
    ) -> MediaAsset:
        """Look up ownership/state/compatibility for one asset id, once per unique id.

        Owner-mismatch/DB-missing/deleting/quarantined failures propagate as
        AppException (full request failure), per get_owned_media_asset_for_read's
        existing contract. Expiry is only evaluated under include_media=true and
        only for TEMPORARY assets, read from the same UoW lock scope that fetched
        the asset.
        """
        if media_asset_id in state.resolved_assets:
            asset = state.resolved_assets[media_asset_id]
            if not request.include_media:
                _validate_part_asset_compatibility(part, asset)
            return asset

        async with self._uow:
            asset = await get_owned_media_asset_for_read(self._uow, request.user_id, media_asset_id)
            _validate_part_asset_compatibility(part, asset)
            if request.include_media and asset.state is MediaAssetState.TEMPORARY:
                assert asset.expires_at is not None, "TEMPORARY media assets always carry an expiry"
                db_now = await self._uow.database_clock.get_now()
                if asset.expires_at <= db_now:
                    state.expired_asset_ids.add(media_asset_id)
        state.resolved_assets[media_asset_id] = asset
        return asset

    async def _resolve_bytes(
        self,
        request: ExportTemporaryChatUseCaseRequest,
        state: _MediaResolutionState,
        media_asset_id: MediaAssetId,
        part: ContentPart,
        asset: MediaAsset,
    ) -> None:
        """Resolve ZIP-member bytes for one media-bearing part under include_media=true.

        Every branch here is a per-asset skip (never a full-request failure):
        expiry, storage/variant failure, the total byte cap, and
        not-yet-byte-exportable part types (OutputAudioPart/DocumentPart) all
        increment the skip count instead of raising.
        """
        if media_asset_id in state.expired_asset_ids:
            state.mark_skipped(media_asset_id)
            return
        if not isinstance(part, _BYTES_EXPORTABLE_PART_TYPES):
            state.mark_skipped(media_asset_id)
            return
        if state.has_member(media_asset_id) or media_asset_id in state.skipped_media_asset_ids:
            return

        try:
            variant = select_media_variant(asset, MediaRepresentation.FULL)
            data = await self._storage.get(variant.storage_key)
        except AppException, KeyError, FileNotFoundError:
            state.mark_skipped(media_asset_id)
            return

        if state.total_bytes + len(data) > request.max_media_total_bytes:
            state.mark_skipped(media_asset_id)
            return

        state.total_bytes += len(data)
        state.media_items.append(
            ExportedMediaItem(
                media_asset_id=media_asset_id,
                relative_path=media_relative_path(media_asset_id, asset.original_filename, variant.content_type),
                content_type=variant.content_type,
                data=data,
                size_bytes=len(data),
            )
        )
