"""Tests for ZIP chat import."""

import asyncio
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import MagicMock

import pytest

import filomesa.usecase.export.import_chat_with_media as import_chat_with_media_module
from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    ContentPartType,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    TextPart,
)
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetPartMetadata,
    MediaAssetState,
    MediaVariantKind,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.toml_export import format_toml_with_multiline_strings
from filomesa.usecase.export.import_chat_archive import ArchiveLimits, read_archive
from filomesa.usecase.export.import_chat_with_media import (
    ImportChatWithMediaUseCase,
    ImportChatWithMediaUseCaseRequest,
    build_imported_domain_messages,
)
from tests.fakes.media_storage import FakeMediaStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _ImageTransformer:
    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        return (
            TransformedImageVariant(
                kind=MediaVariantKind.ORIGINAL,
                data=b"normalized-image:" + raw_data,
                content_type="image/avif",
                extension="avif",
                properties=ImageProperties(width=10, height=20),
            ),
        )

    def close(self) -> None:
        return None


SOURCE_MEMBER_BYTES = b"source-image"


def _use_case(storage: FakeMediaStorage, uow: StubUnitOfWork) -> ImportChatWithMediaUseCase:
    return ImportChatWithMediaUseCase(
        storage,
        uow,
        _ImageTransformer(),
        MediaSettings(),
        audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
    )


def _archive_payload(
    user_id: uuid.UUID,
    *,
    include_document: bool = False,
    part_metadata: dict[str, object] | None = None,
    archive_format: str = "json",
) -> tuple[bytes, uuid.UUID, uuid.UUID]:
    """Build an archive whose image member is SOURCE_MEMBER_BYTES.

    part_metadata overrides the raw image part keys the document owns (filename,
    original_size_bytes); a None value is written as an explicit null and the TOML
    format omits nulls, matching the real exporter.
    """
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    image_asset_id = uuid.uuid4()
    image = ImagePart(
        type=ContentPartType.IMAGE,
        media_type="image/png",
        media_asset_id=image_asset_id,
    )
    parts: list[ContentPart] = [TextPart(type=ContentPartType.TEXT, text="hello"), image]
    document_asset_id = uuid.uuid4()
    if include_document:
        parts.append(
            DocumentPart(
                type=ContentPartType.DOCUMENT,
                media_type="application/pdf",
                media_asset_id=document_asset_id,
                title="notes.pdf",
            )
        )
    now = datetime.now(UTC)
    messages_payload: list[dict[str, object]] = []
    payload: dict[str, object] = {
        "export_info": {"exported_at": now.isoformat(), "format_version": "5.0"},
        "session": {
            "id": str(session_id),
            "user_id": str(user_id),
            "title": "Imported chat",
            "created_at": now.isoformat(),
            "last_activity": now.isoformat(),
            "revision": 1,
            "metadata": ChatSessionMetadata(message_count=1, models_used=None).model_dump(mode="json"),
            "preview": "hello",
        },
        "messages": messages_payload,
    }
    messages_payload.append(
        {
            "id": str(message_id),
            "role": MessageRole.USER.value,
            "parts": [part.model_dump(mode="json") for part in parts],
            "session_id": str(session_id),
            "user_id": str(user_id),
            "parent_chat_message_id": None,
            "continuation_source_message_id": None,
            "deleted_source_message_id": None,
            "edited_source_message_id": None,
            "created_at": now.isoformat(),
        }
    )
    message_parts = messages_payload[0]["parts"]
    assert isinstance(message_parts, list)
    assert isinstance(message_parts[1], dict)
    message_parts[1]["export_relative_path"] = f"media/{image_asset_id}_photo.png"
    document_metadata = (
        {"filename": "photo.png", "original_size_bytes": len(SOURCE_MEMBER_BYTES)}
        if part_metadata is None
        else part_metadata
    )
    for key, value in document_metadata.items():
        message_parts[1][key] = value
    if include_document:
        assert isinstance(message_parts[2], dict)
        message_parts[2]["export_relative_path"] = f"media/{document_asset_id}_notes.pdf"

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        if archive_format == "toml":
            archive.writestr("chat.toml", format_toml_with_multiline_strings(json.loads(json.dumps(payload))))
        else:
            archive.writestr("chat.json", json.dumps(payload))
        archive.writestr(f"media/{image_asset_id}_photo.png", SOURCE_MEMBER_BYTES)
        if include_document:
            archive.writestr(f"media/{document_asset_id}_notes.pdf", b"source-document")
    return buffer.getvalue(), image_asset_id, document_asset_id


def _reversed_self_fk_archive(user_id: uuid.UUID) -> bytes:
    """Build a portable archive whose dependent message precedes its source."""
    session_id = uuid.uuid4()
    source_id = uuid.uuid4()
    dependent_id = uuid.uuid4()
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "export_info": {"exported_at": now.isoformat(), "format_version": "5.0"},
        "session": {
            "id": str(session_id),
            "user_id": str(user_id),
            "title": "Imported self-FK order",
            "created_at": now.isoformat(),
            "last_activity": now.isoformat(),
            "revision": 1,
            "metadata": ChatSessionMetadata(message_count=2, models_used=None).model_dump(mode="json"),
            "preview": "dependent",
        },
        "messages": [
            {
                "id": str(dependent_id),
                "role": MessageRole.USER.value,
                "parts": [TextPart(type=ContentPartType.TEXT, text="dependent").model_dump(mode="json")],
                "session_id": str(session_id),
                "user_id": str(user_id),
                "parent_chat_message_id": str(source_id),
                "continuation_source_message_id": str(source_id),
                "deleted_source_message_id": None,
                "edited_source_message_id": str(source_id),
                "created_at": now.isoformat(),
            },
            {
                "id": str(source_id),
                "role": MessageRole.ASSISTANT.value,
                "parts": [TextPart(type=ContentPartType.TEXT, text="source").model_dump(mode="json")],
                "session_id": str(session_id),
                "user_id": str(user_id),
                "parent_chat_message_id": None,
                "continuation_source_message_id": None,
                "deleted_source_message_id": None,
                "edited_source_message_id": None,
                "created_at": now.isoformat(),
            },
        ],
    }
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("chat.json", json.dumps(payload))
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_import_rekeys_media_and_creates_new_session() -> None:
    user_id = uuid.uuid4()
    archive, source_media_id, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    result = await _use_case(storage, uow).execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert result.session.user_id == user_id
    assert result.session.title == "Imported chat"
    assert len(result.saved_messages) == 1
    imported_part = result.saved_messages[0].parts[1]
    assert isinstance(imported_part, ImagePart)
    assert imported_part.media_asset_id != source_media_id
    assert imported_part.media_type == "image/avif"
    assert len(uow.media_asset.assets) == 1
    assert source_media_id not in uow.media_asset.assets
    assert storage.objects
    uow.assert_committed()


@pytest.mark.asyncio
async def test_temporary_import_creates_expiring_assets_without_session_or_message_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:
            return fixed_now if tz is not None else fixed_now.replace(tzinfo=None)

    monkeypatch.setattr(import_chat_with_media_module, "datetime", FixedDatetime)
    user_id = uuid.uuid4()
    archive_data, source_media_id, _ = _archive_payload(user_id)
    archive_message_id = read_archive(archive_data).document.messages[0].id
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()
    usecase = _use_case(storage, uow)

    first = await usecase.execute_temporary(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive_data))
    second = await usecase.execute_temporary(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive_data))

    assets = list(uow.media_asset.assets.values())
    assert len(assets) == 2
    assert all(asset.state is MediaAssetState.TEMPORARY for asset in assets)
    expected_expiry = fixed_now + timedelta(hours=MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS)
    assert {asset.expires_at for asset in assets} == {expected_expiry}
    assert not uow.chat_session_query._sessions
    assert not uow.chat_message_query._messages
    assert first.title == second.title == "Imported chat"
    assert first.messages[0].id != archive_message_id
    assert second.messages[0].id != first.messages[0].id
    first_part = first.messages[0].parts[1]
    assert isinstance(first_part, ImagePart)
    assert first_part.media_asset_id != source_media_id
    assert first_part.media_asset_id in first.media_part_metadata
    assert all(value == b"normalized-image:" + SOURCE_MEMBER_BYTES for value in storage.objects.values())
    uow.assert_committed()


@pytest.mark.asyncio
async def test_temporary_import_rekeys_messages_and_remaps_parent_and_source_references() -> None:
    user_id = uuid.uuid4()
    archive = _reversed_self_fk_archive(user_id)
    source_document = read_archive(archive).document.messages

    result = await _use_case(FakeMediaStorage(), StubUnitOfWork()).execute_temporary(
        ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive)
    )

    assert [message.id for message in result.messages] != [message.id for message in source_document]
    dependent, source = result.messages
    assert dependent.parent_chat_message_id == source.id
    assert dependent.continuation_source_message_id == source.id
    assert dependent.edited_source_message_id == source.id


@pytest.mark.asyncio
@pytest.mark.parametrize("archive_format", ["json", "toml"])
@pytest.mark.parametrize(
    ("part_metadata", "expected_filename"),
    [
        ({"filename": "a.jpeg", "original_size_bytes": 999_999}, "a.jpeg"),
        ({"filename": "a.jpeg", "original_size_bytes": None}, "a.jpeg"),
        ({"filename": None, "original_size_bytes": 7}, None),
        ({}, None),
    ],
)
async def test_import_keeps_document_filename_and_recomputes_size_from_archive_member_bytes(
    archive_format: str, part_metadata: dict[str, object], expected_filename: str | None
) -> None:
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id, part_metadata=part_metadata, archive_format=archive_format)
    uow = StubUnitOfWork()

    result = await _use_case(FakeMediaStorage(), uow).execute(
        ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive)
    )

    (asset,) = uow.media_asset.assets.values()
    assert asset.original_filename == expected_filename
    # The stored variant (normalized-image:...) differs in length from the 12-byte archive member.
    assert asset.source_size_bytes == len(SOURCE_MEMBER_BYTES) == 12
    assert asset.variants[0].size_bytes != asset.source_size_bytes
    assert result.media_part_metadata == {
        asset.id: MediaAssetPartMetadata(filename=expected_filename, original_size_bytes=12)
    }


@pytest.mark.asyncio
async def test_import_orders_batch_self_fk_sources_before_dependents() -> None:
    """ZIP imports accept portable message order independent of self-FK direction."""
    user_id = uuid.uuid4()
    result = await _use_case(FakeMediaStorage(), StubUnitOfWork()).execute(
        ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=_reversed_self_fk_archive(user_id))
    )

    assert len(result.saved_messages) == 2
    source, dependent = result.saved_messages
    assert source.parent_chat_message_id is None
    assert dependent.parent_chat_message_id == source.id
    assert dependent.continuation_source_message_id == source.id
    assert dependent.edited_source_message_id == source.id


@pytest.mark.asyncio
async def test_document_part_is_dropped_and_reported_as_skipped() -> None:
    user_id = uuid.uuid4()
    archive, _, document_media_id = _archive_payload(user_id, include_document=True)
    result = await _use_case(FakeMediaStorage(), StubUnitOfWork()).execute(
        ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive)
    )

    assert result.skipped_media_asset_ids == [document_media_id]
    assert all(not isinstance(part, DocumentPart) for part in result.saved_messages[0].parts)


@pytest.mark.asyncio
async def test_other_user_archive_is_rejected_before_storage_or_database_write() -> None:
    archive, _, _ = _archive_payload(uuid.uuid4())
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()
    with pytest.raises(AppException) as exc_info:
        await _use_case(storage, uow).execute(ImportChatWithMediaUseCaseRequest(user_id=uuid.uuid4(), zip_data=archive))

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_PARSE_ERROR
    assert storage.objects == {}
    uow.assert_not_committed()


def test_portable_import_mapping_preserves_provider_options_in_generation_snapshot() -> None:
    from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot
    from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
    from filomesa.presentation.schemas.export import ChatPortableImportDocumentMessage

    expected = ProviderRequestOptions.model_validate(
        {"chat_template_kwargs": {"template": "x" * 2048, "rows": ["a" * 512, "b"]}}
    )
    source = ChatPortableImportDocumentMessage(
        id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="answer")],
        session_id=None,
        user_id=None,
        parent_chat_message_id=None,
        generation_request=GenerationRequestSnapshot(provider_request_options=expected),
    )
    imported = build_imported_domain_messages([source], {}, {})

    assert imported[0].generation_request is not None
    assert imported[0].generation_request.provider_request_options == expected


@pytest.mark.parametrize(
    "limits",
    [
        ArchiveLimits(max_archive_bytes=1),
        ArchiveLimits(max_uncompressed_bytes=1),
        ArchiveLimits(max_members=1),
    ],
)
def test_archive_reader_rejects_each_resource_limit_independently(limits: ArchiveLimits) -> None:
    archive, _, _ = _archive_payload(uuid.uuid4())

    with pytest.raises(AppException) as exc_info:
        read_archive(archive, limits)

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_FILE_TOO_LARGE


def test_empty_archive_is_rejected_as_invalid_format() -> None:
    with pytest.raises(AppException) as exc_info:
        read_archive(b"")

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_INVALID_FORMAT


@pytest.mark.asyncio
async def test_database_asset_failure_deletes_stored_media_without_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    async def fail_create(_asset: object) -> object:
        raise RuntimeError("database asset failure")

    monkeypatch.setattr(uow.media_asset, "create", fail_create)

    with pytest.raises(RuntimeError, match="database asset failure"):
        await _use_case(storage, uow).execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert storage.objects == {}
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_late_validation_failure_deletes_stored_media_without_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    def fail_validation(_message: object, _settings: object) -> None:
        raise RuntimeError("late validation failure")

    monkeypatch.setattr(import_chat_with_media_module, "validate_text_attachment_limits", fail_validation)

    with pytest.raises(RuntimeError, match="late validation failure"):
        await _use_case(storage, uow).execute(ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive))

    assert storage.objects == {}
    uow.assert_not_committed()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [RuntimeError("asset write failed"), asyncio.CancelledError()])
async def test_temporary_asset_failure_or_cancellation_deletes_stored_media_without_commit(
    monkeypatch: pytest.MonkeyPatch, failure: BaseException
) -> None:
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    async def fail_create(_asset: object) -> object:
        raise failure

    monkeypatch.setattr(uow.media_asset, "create", fail_create)

    with pytest.raises(type(failure)):
        await _use_case(storage, uow).execute_temporary(
            ImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive)
        )

    assert storage.objects == {}
    uow.assert_not_committed()


def test_import_message_conversion_rejects_duplicate_and_external_parent_ids() -> None:
    from filomesa.presentation.schemas.export import ChatPortableImportDocumentMessage

    source_id = uuid.uuid4()
    message = ChatPortableImportDocumentMessage(
        id=source_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
        session_id=None,
        user_id=None,
        parent_chat_message_id=None,
    )
    with pytest.raises(AppException, match="duplicate message IDs"):
        build_imported_domain_messages([message, message], {}, {})

    external_parent = message.model_copy(update={"parent_chat_message_id": uuid.uuid4()})
    with pytest.raises(AppException, match="outside the portable document"):
        build_imported_domain_messages([external_parent], {}, {})


def test_import_message_conversion_rewrites_input_audio_provider_format() -> None:
    from filomesa.presentation.schemas.export import ChatPortableImportDocumentMessage

    source_media_id = uuid.uuid4()
    imported_media_id = uuid.uuid4()
    message = ChatPortableImportDocumentMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=source_media_id,
                media_type="audio/wav",
                format="wav",
            )
        ],
        session_id=None,
        user_id=None,
        parent_chat_message_id=None,
    )

    converted = build_imported_domain_messages(
        [message], {source_media_id: imported_media_id}, {imported_media_id: "audio/mpeg"}
    )[0].parts[0]
    assert isinstance(converted, InputAudioPart)
    assert converted.media_asset_id == imported_media_id
    assert converted.media_type == "audio/mpeg"
    assert converted.format == "mp3"


def test_import_message_conversion_rejects_unimported_media_reference() -> None:
    from filomesa.presentation.schemas.export import ChatPortableImportDocumentMessage

    part = ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=uuid.uuid4())
    message = ChatPortableImportDocumentMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[part],
        session_id=None,
        user_id=None,
        parent_chat_message_id=None,
    )

    with pytest.raises(AppException, match="no imported asset"):
        build_imported_domain_messages([message], {}, {})
