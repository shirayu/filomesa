"""Import a portable chat document and its embedded media in one transaction."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import (
    MediaAssetId,
    MessageId,
    UserId,
    generate_message_id,
    generate_session_id,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_constraints import audio_provider_format
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages_runtime_selection import initialize_new_session_runtime_selection
from filomesa.usecase.common.chat import (
    save_prepared_messages,
    validate_text_attachment_limits,
)
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.persisted_mutation_command_execution import execute_create_only_session_mutation
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionContext
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.export.import_chat_archive import (
    ArchiveLimits,
    media_specs,
    read_archive,
    validate_ownership,
)
from filomesa.usecase.export.import_chat_media import ImportMediaPersister
from filomesa.usecase.export.import_decision_series import validate_document_decision_series
from filomesa.usecase.export.import_source_hash import compute_import_source_hash, media_content_digests

_SUPPORTED_MEDIA_PARTS = (ImagePart, InputAudioPart, OutputAudioPart)


class ImportChatWithMediaUseCaseRequest(UseCaseRequest):
    """Request for importing one ZIP archive into a new chat session."""

    user_id: UserId
    zip_data: bytes


class ImportChatWithMediaUseCaseResponse(UseCaseResponse):
    """Result of a successful ZIP import."""

    session: ChatSession
    saved_messages: list[ChatMessage]
    media_part_metadata: MediaPartMetadataMap
    skipped_media_asset_ids: list[MediaAssetId]


class TemporaryImportChatWithMediaUseCaseResponse(UseCaseResponse):
    """Result of importing a ZIP archive into temporary chat state."""

    title: str | None
    messages: list[ChatMessage]
    media_part_metadata: MediaPartMetadataMap


class PortableMessageLike(Protocol):
    """Fields required to convert a portable message into a domain message."""

    id: MessageId
    role: MessageRole
    parts: list[ContentPart]
    parent_chat_message_id: MessageId | None
    continuation_source_message_id: MessageId | None
    edited_source_message_id: MessageId | None
    created_at: datetime | None
    generation_request: GenerationRequestSnapshot | None
    generation_result: GenerationResult | None
    generation_telemetry: GenerationTelemetry | None


def build_imported_domain_messages(
    messages: Sequence[PortableMessageLike],
    media_asset_ids: Mapping[MediaAssetId, MediaAssetId],
    media_content_types: Mapping[MediaAssetId, str],
) -> list[ChatMessage]:
    """Convert portable messages into new-session domain messages."""
    message_id_map = _build_message_id_map(messages)
    return [
        _build_imported_domain_message(message, message_id_map, media_asset_ids, media_content_types)
        for message in messages
    ]


def _build_message_id_map(messages: Sequence[PortableMessageLike]) -> dict[MessageId, MessageId]:
    message_id_map: dict[MessageId, MessageId] = {}
    for message in messages:
        if message.id in message_id_map:
            raise AppException(ChatErrorCode.IMPORT_PARSE_ERROR, "Portable document contains duplicate message IDs")
        message_id_map[message.id] = generate_message_id()
    return message_id_map


def _convert_import_part(
    part: ContentPart,
    media_asset_ids: Mapping[MediaAssetId, MediaAssetId],
    media_content_types: Mapping[MediaAssetId, str],
) -> ContentPart | None:
    if isinstance(part, DocumentPart):
        return None
    if not isinstance(part, _SUPPORTED_MEDIA_PARTS):
        return part
    imported_media_asset_id: MediaAssetId | None = media_asset_ids.get(part.media_asset_id)
    if imported_media_asset_id is None:
        raise AppException(ChatErrorCode.IMPORT_PARSE_ERROR, "Media part has no imported asset")
    imported_content_type = media_content_types[imported_media_asset_id]
    updates: dict[str, object] = {
        "media_asset_id": imported_media_asset_id,
        "media_type": imported_content_type,
    }
    if isinstance(part, InputAudioPart):
        updates["format"] = audio_provider_format(imported_content_type)
    return part.model_copy(update=updates)


def _convert_import_parts(
    parts: list[ContentPart],
    media_asset_ids: Mapping[MediaAssetId, MediaAssetId],
    media_content_types: Mapping[MediaAssetId, str],
) -> list[ContentPart]:
    return [
        converted
        for part in parts
        if (converted := _convert_import_part(part, media_asset_ids, media_content_types)) is not None
    ]


def _build_imported_domain_message(
    message: PortableMessageLike,
    message_id_map: Mapping[MessageId, MessageId],
    media_asset_ids: Mapping[MediaAssetId, MediaAssetId],
    media_content_types: Mapping[MediaAssetId, str],
) -> ChatMessage:
    parent_chat_message_id: MessageId | None = _remap_message_id(
        message.parent_chat_message_id, message_id_map, required=True
    )
    continuation_source_message_id: MessageId | None = _remap_message_id(
        message.continuation_source_message_id, message_id_map, required=False
    )
    edited_source_message_id: MessageId | None = _remap_message_id(
        message.edited_source_message_id, message_id_map, required=False
    )
    return ChatMessage(
        id=message_id_map[message.id],
        parent_chat_message_id=parent_chat_message_id,
        created_at=message.created_at,
        role=message.role,
        parts=_convert_import_parts(message.parts, media_asset_ids, media_content_types),
        generation_request=message.generation_request,
        generation_result=message.generation_result,
        generation_telemetry=message.generation_telemetry,
        continuation_source_message_id=continuation_source_message_id,
        edited_source_message_id=edited_source_message_id,
    )


def _remap_message_id(
    message_id: MessageId | None,
    message_id_map: Mapping[MessageId, MessageId],
    *,
    required: bool,
) -> MessageId | None:
    if message_id is None:
        return None
    remapped = message_id_map.get(message_id)
    if remapped is None and required:
        raise AppException(
            ChatErrorCode.INVALID_PARENT_RELATIONSHIP, "Message reference is outside the portable document"
        )
    return remapped


class ImportChatWithMediaUseCase:
    """Import a ZIP archive, persist its media, then create its chat session."""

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

    async def execute(self, request: ImportChatWithMediaUseCaseRequest) -> ImportChatWithMediaUseCaseResponse:
        archive = read_archive(request.zip_data, self._archive_limits)
        validate_ownership(archive.document, request.user_id)
        validate_document_decision_series(archive.document)
        media_spec_result = media_specs(archive)
        specs = media_spec_result[0]
        skipped_media_asset_ids: list[MediaAssetId] = media_spec_result[1]
        import_source_hash = compute_import_source_hash(archive, media_content_digests(specs))
        stored_keys: list[MediaObjectKey] = []
        try:
            async with self._uow:
                duplicate = await self._uow.chat_session_query.get_session_by_import_source_hash_for_user(
                    request.user_id, import_source_hash
                )
                if duplicate is not None:
                    raise AppException(
                        ChatErrorCode.IMPORT_DUPLICATE_ARCHIVE,
                        "An archive with identical content has already been imported",
                    )
                media_asset_ids: dict[MediaAssetId, MediaAssetId] = {}
                media_content_types: dict[MediaAssetId, str] = {}
                for spec in specs:
                    media_asset_id, content_type, keys = await self._media_persister.persist(
                        spec,
                        request.user_id,
                        state=MediaAssetState.PERSISTENT,
                        expires_at=None,
                    )
                    stored_keys.extend(keys)
                    media_asset_ids[spec.source_media_asset_id] = media_asset_id
                    media_content_types[media_asset_id] = content_type

                domain_messages = build_imported_domain_messages(
                    archive.document.messages,
                    media_asset_ids,
                    media_content_types,
                )
                for message in domain_messages:
                    validate_text_attachment_limits(message, self._media_settings)

                create_result = await execute_create_only_session_mutation(
                    PersistedMutationExecutionContext(
                        mutation_id=PersistedMutationId.IMPORT_SESSION,
                        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API,
                        persisted_step_kind=PersistedMutationStepKind.SESSION_IMPORT_CREATE,
                        evidence_source=PersistedMutationRevisionBatonSource.CREATED_SESSION,
                    ),
                    command=lambda: self._uow.chat_session_command.create_session(
                        ChatSession.create(
                            session_id=generate_session_id(),
                            user_id=request.user_id,
                            title=archive.document.session.title,
                            import_source_hash=import_source_hash,
                        )
                    ),
                )
                session = create_result.session
                final_messages = [
                    message.model_copy(update={"session_id": session.id, "user_id": request.user_id})
                    for message in domain_messages
                ]
                saved_messages = await save_prepared_messages(self._uow, session.id, final_messages)
                await initialize_new_session_runtime_selection(self._uow, session.id, saved_messages)
                await self._uow.commit()
        except BaseException as exc:
            await self._delete_stored_keys(stored_keys, cause=exc)
            if isinstance(exc, AppException) and exc.error_code == DatabaseErrorCode.UNIQUE_CONSTRAINT_VIOLATION:
                raise AppException(
                    ChatErrorCode.IMPORT_DUPLICATE_ARCHIVE,
                    "An archive with identical content has already been imported",
                ) from exc
            raise

        # Read after commit: a metadata failure must not roll back the committed import.
        async with self._uow:
            media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, saved_messages)

        return ImportChatWithMediaUseCaseResponse(
            session=session,
            saved_messages=saved_messages,
            media_part_metadata=media_part_metadata,
            skipped_media_asset_ids=skipped_media_asset_ids,
        )

    async def execute_temporary(
        self, request: ImportChatWithMediaUseCaseRequest
    ) -> TemporaryImportChatWithMediaUseCaseResponse:
        """Import archive media as temporary assets without creating session or message rows."""
        archive = read_archive(request.zip_data, self._archive_limits)
        validate_ownership(archive.document, request.user_id)
        validate_document_decision_series(archive.document)
        specs, _skipped_media_asset_ids = media_specs(archive)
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
            await self._delete_stored_keys(stored_keys, cause=exc)
            raise

        # Temporary media metadata is read after commit; expiry cleanup owns committed assets on failure.
        async with self._uow:
            media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, messages)

        return TemporaryImportChatWithMediaUseCaseResponse(
            title=archive.document.session.title,
            messages=messages,
            media_part_metadata=media_part_metadata,
        )

    async def _delete_stored_keys(self, keys: list[MediaObjectKey], *, cause: BaseException) -> None:
        await self._media_persister.delete_stored_keys(keys, cause=cause)
