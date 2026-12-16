"""Import chat ZIP media for temporary chat state."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.common.chat import validate_text_attachment_limits
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.export.import_chat_archive import (
    ArchiveLimits,
    media_specs,
    read_archive,
    validate_ownership,
)
from filomesa.usecase.export.import_chat_media import ImportMediaPersister
from filomesa.usecase.export.import_chat_with_media import build_imported_domain_messages
from filomesa.usecase.export.import_decision_series import validate_document_decision_series


class TemporaryImportChatWithMediaUseCaseRequest(UseCaseRequest):
    """Request for importing one ZIP archive into temporary chat state."""

    user_id: UserId
    zip_data: bytes


class TemporaryImportChatWithMediaUseCaseResponse(UseCaseResponse):
    """Message snapshot returned by a temporary ZIP import."""

    title: str | None
    messages: list[ChatMessage]
    media_part_metadata: MediaPartMetadataMap


class ImportTemporaryChatWithMediaUseCase:
    """Persist temporary media and return imported messages without creating chat rows."""

    def __init__(
        self,
        storage: MediaStorageInterface,
        uow: UnitOfWorkInterface,
        image_transformer: ImageTransformerInterface,
        media_settings: MediaSettings,
        archive_limits: ArchiveLimits | None = None,
        *,
        audio_sanitizer: AudioSanitizerInterface,
    ) -> None:
        self._uow = uow
        self._media_persister = ImportMediaPersister(storage, uow, image_transformer, audio_sanitizer)
        self._media_settings = media_settings
        self._archive_limits = archive_limits or ArchiveLimits()

    async def execute(
        self, request: TemporaryImportChatWithMediaUseCaseRequest
    ) -> TemporaryImportChatWithMediaUseCaseResponse:
        archive = read_archive(request.zip_data, self._archive_limits)
        validate_ownership(archive.document, request.user_id)
        validate_document_decision_series(archive.document)
        media_spec_result = media_specs(archive)
        specs = media_spec_result[0]
        stored_keys: list[MediaObjectKey] = []
        expires_at = datetime.now(UTC) + timedelta(hours=MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS)
        try:
            async with self._uow:
                media_asset_ids: dict[MediaAssetId, MediaAssetId] = {}
                media_content_types: dict[MediaAssetId, str] = {}
                for spec in specs:
                    media_asset_id, content_type, keys = await self._media_persister.persist(
                        spec,
                        request.user_id,
                        state=MediaAssetState.TEMPORARY,
                        expires_at=expires_at,
                    )
                    stored_keys.extend(keys)
                    media_asset_ids[spec.source_media_asset_id] = media_asset_id
                    media_content_types[media_asset_id] = content_type

                messages = build_imported_domain_messages(
                    archive.document.messages,
                    media_asset_ids,
                    media_content_types,
                )
                for message in messages:
                    validate_text_attachment_limits(message, self._media_settings)
                await self._uow.commit()
        except BaseException as exc:
            await self._media_persister.delete_stored_keys(stored_keys, cause=exc)
            raise

        async with self._uow:
            media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, messages)

        return TemporaryImportChatWithMediaUseCaseResponse(
            title=archive.document.session.title,
            messages=messages,
            media_part_metadata=media_part_metadata,
        )
