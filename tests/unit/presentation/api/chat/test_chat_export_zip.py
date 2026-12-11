"""Tests for the single-session ZIP export endpoint."""

import json
import threading
import uuid
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import UploadFile

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, InputAudioPart
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaAssetPartMetadata, MediaVariantKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.api.chat_export import (
    build_chat_bytes,
    build_zip_bytes,
    export_chat_session_zip,
    export_chat_sessions_zip,
)
from filomesa.presentation.api.chat_import import import_chat_session_zip
from filomesa.presentation.constants import _build_chat_export_filename
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.requests.export import ExportSessionsZipRequest
from filomesa.usecase.chat.get_chat_history import GetChatHistoryUseCaseResponse
from filomesa.usecase.export.export_chat_with_media import (
    ExportChatWithMediaUseCase,
    ExportChatWithMediaUseCaseResponse,
    ExportedMediaItem,
)
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase
from tests.fakes.media_storage import FakeMediaStorage
from tests.settings_factory import make_test_settings
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def mock_usecase() -> AsyncMock:
    return AsyncMock(spec=ExportChatWithMediaUseCase)


@pytest.fixture
def sample_session(sample_user: User) -> ChatSession:
    now = datetime.now(UTC)
    assert sample_user.id is not None
    return ChatSession(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        title="Media session",
        created_at=now,
        last_activity=now,
    )


@pytest.fixture
def image_message(sample_session: ChatSession, sample_user: User) -> ChatMessage:
    assert sample_user.id is not None
    media_asset_id = uuid.uuid4()
    message = make_text_message(
        MessageRole.USER,
        "look at this",
        message_id=uuid.uuid4(),
        session_id=sample_session.id,
        user_id=sample_user.id,
    )
    message.parts = [
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=media_asset_id),
    ]
    message.created_at = datetime.now(UTC)
    return message


def _response(
    session: ChatSession,
    messages: list[ChatMessage],
    media_items: list[ExportedMediaItem],
    skipped_media_asset_ids: list[uuid.UUID] | None = None,
) -> ExportChatWithMediaUseCaseResponse:
    return ExportChatWithMediaUseCaseResponse(
        history=GetChatHistoryUseCaseResponse(
            media_part_metadata={
                part.media_asset_id: MediaAssetPartMetadata(filename="a.jpeg", original_size_bytes=4096)
                for message in messages
                for part in message.parts
                if isinstance(part, (ImagePart, InputAudioPart))
            },
            exported_at=datetime.now(UTC),
            session=session,
            messages=messages,
            total_count=len(messages),
            workflow_execution_entries=[],
            workflow_execution_next_cursor=None,
        ),
        media_items=media_items,
        skipped_media_asset_ids=skipped_media_asset_ids or [],
    )


class _RoundTripImageTransformer:
    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        return (
            TransformedImageVariant(
                kind=MediaVariantKind.ORIGINAL,
                data=raw_data,
                content_type="image/png",
                extension="png",
                properties=ImageProperties(width=10, height=10),
            ),
        )

    def close(self) -> None:
        return None


def test_build_chat_export_filename_uses_utc_second_precision() -> None:
    now = datetime(2024, 12, 31, 23, 59, 58, 999999, tzinfo=UTC)

    assert _build_chat_export_filename(now) == "chat-export-2024-12-31T23-59-58.zip"


def test_multi_session_zip_request_does_not_shadow_runtime_session_limit() -> None:
    """The runtime setting, rather than a static schema bound, owns the session limit."""
    request = ExportSessionsZipRequest(session_ids=[uuid.uuid4() for _ in range(31)])

    assert len(request.session_ids) == 31


@pytest.mark.asyncio
async def test_zip_export_contains_chat_json_and_media_file(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
    image_message: ChatMessage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The ZIP has a chat.json entry and the referenced media under media/."""
    assert isinstance(image_message.parts[0], ImagePart)
    media_asset_id = image_message.parts[0].media_asset_id
    media_item = ExportedMediaItem(
        media_asset_id=media_asset_id,
        relative_path=f"media/{media_asset_id}_photo.png",
        content_type="image/png",
        data=b"fake-png-bytes",
        size_bytes=14,
    )
    mock_usecase.execute.return_value = _response(sample_session, [image_message], [media_item])
    loop_thread_id = threading.get_ident()
    worker_thread_ids: set[int] = set()

    def serialize_on_worker(document: ChatPortableDocument, export_format: ChatExportFormat) -> bytes:
        worker_thread_ids.add(threading.get_ident())
        return build_chat_bytes(document, export_format)

    def compress_on_worker(entries: list[tuple[str, bytes]]) -> bytes:
        worker_thread_ids.add(threading.get_ident())
        return build_zip_bytes(entries)

    monkeypatch.setattr("filomesa.presentation.api.chat_export.build_chat_bytes", serialize_on_worker)
    monkeypatch.setattr("filomesa.presentation.api.chat_export.build_zip_bytes", compress_on_worker)

    with patch(
        "filomesa.presentation.api.chat_export._build_chat_export_filename",
        return_value="chat-export-2024-12-31T23-59-58.zip",
    ) as build_filename:
        response = await export_chat_session_zip(
            session_id=sample_session.id,
            format=ChatExportFormat.JSON,
            current_user=sample_user,
            usecase=mock_usecase,
            settings=make_test_settings(),
        )

    assert response.media_type == "application/zip"
    assert worker_thread_ids
    assert loop_thread_id not in worker_thread_ids
    assert response.headers["content-disposition"] == 'attachment; filename="chat-export-2024-12-31T23-59-58.zip"'
    build_filename.assert_called_once_with()

    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        names = archive.namelist()
        assert "chat.json" in names
        assert media_item.relative_path in names
        assert archive.read(media_item.relative_path) == b"fake-png-bytes"
        chat_json = archive.read("chat.json").decode("utf-8")
        assert str(media_asset_id) in chat_json
        assert media_item.relative_path in chat_json


@pytest.mark.asyncio
async def test_zip_export_output_can_be_imported_without_browser_conversion(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
    image_message: ChatMessage,
) -> None:
    assert isinstance(image_message.parts[0], ImagePart)
    expected_options = ProviderRequestOptions.model_validate(
        {"chat_template_kwargs": {"template": "x" * 2048, "rows": [{"name": "a" * 512}, {"name": "b"}]}}
    )
    image_message.role = MessageRole.ASSISTANT
    image_message.generation_request = GenerationRequestSnapshot(provider_request_options=expected_options)
    source_media_id = image_message.parts[0].media_asset_id
    media_item = ExportedMediaItem(
        media_asset_id=source_media_id,
        relative_path=f"media/{source_media_id}_photo.png",
        content_type="image/png",
        data=b"fake-png-bytes",
        size_bytes=14,
    )
    mock_usecase.execute.return_value = _response(sample_session, [image_message], [media_item])

    exported = await export_chat_session_zip(
        session_id=sample_session.id,
        format=ChatExportFormat.JSON,
        current_user=sample_user,
        usecase=mock_usecase,
        settings=make_test_settings(),
    )
    imported = await import_chat_session_zip(
        file=UploadFile(file=BytesIO(exported.body), filename="chat.zip"),
        current_user=sample_user,
        usecase=ImportChatWithMediaUseCase(
            FakeMediaStorage(),
            StubUnitOfWork(),
            _RoundTripImageTransformer(),
            make_test_settings().media,
            audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
        ),
        settings=make_test_settings(),
    )

    assert imported.saved_message_count == 1
    assert imported.saved_messages[0].generation_request is not None
    assert imported.saved_messages[0].generation_request.provider_request_options == expected_options
    imported_part = imported.saved_messages[0].parts[0]
    assert isinstance(imported_part, ImagePart)
    assert imported_part.media_asset_id != source_media_id


@pytest.mark.asyncio
async def test_zip_export_toml_output_can_be_imported_with_null_required_fields(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
    image_message: ChatMessage,
) -> None:
    """A root message's parent_chat_message_id is null; TOML drops null-valued keys entirely
    (toml_export.py's _drop_none), so the import contract must treat this field as optional
    rather than required, or the omitted key fails Pydantic's "Field required" check.
    """
    assert isinstance(image_message.parts[0], ImagePart)
    assert image_message.parent_chat_message_id is None
    source_media_id = image_message.parts[0].media_asset_id
    media_item = ExportedMediaItem(
        media_asset_id=source_media_id,
        relative_path=f"media/{source_media_id}_photo.png",
        content_type="image/png",
        data=b"fake-png-bytes",
        size_bytes=14,
    )
    mock_usecase.execute.return_value = _response(sample_session, [image_message], [media_item])

    exported = await export_chat_session_zip(
        session_id=sample_session.id,
        format=ChatExportFormat.TOML,
        current_user=sample_user,
        usecase=mock_usecase,
        settings=make_test_settings(),
    )
    imported = await import_chat_session_zip(
        file=UploadFile(file=BytesIO(exported.body), filename="chat.zip"),
        current_user=sample_user,
        usecase=ImportChatWithMediaUseCase(
            FakeMediaStorage(),
            StubUnitOfWork(),
            _RoundTripImageTransformer(),
            make_test_settings().media,
            audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
        ),
        settings=make_test_settings(),
    )

    assert imported.saved_message_count == 1
    imported_part = imported.saved_messages[0].parts[0]
    assert isinstance(imported_part, ImagePart)
    assert imported_part.media_asset_id != source_media_id


@pytest.mark.asyncio
async def test_zip_export_toml_format_uses_chat_toml_entry(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
) -> None:
    """format=toml produces a chat.toml entry instead of chat.json."""
    message = make_text_message(
        MessageRole.USER, "hello", message_id=uuid.uuid4(), session_id=sample_session.id, user_id=sample_user.id
    )
    message.created_at = datetime.now(UTC)
    mock_usecase.execute.return_value = _response(sample_session, [message], [])

    response = await export_chat_session_zip(
        session_id=sample_session.id,
        format=ChatExportFormat.TOML,
        current_user=sample_user,
        usecase=mock_usecase,
        settings=make_test_settings(),
    )

    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        names = archive.namelist()
        assert "chat.toml" in names
        assert "chat.json" not in names


@pytest.mark.asyncio
async def test_zip_export_passes_max_media_total_bytes_from_settings(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
) -> None:
    """The configured export size cap flows from settings into the use-case request."""
    message = make_text_message(
        MessageRole.USER, "hello", message_id=uuid.uuid4(), session_id=sample_session.id, user_id=sample_user.id
    )
    message.created_at = datetime.now(UTC)
    mock_usecase.execute.return_value = _response(sample_session, [message], [])
    settings = make_test_settings()

    await export_chat_session_zip(
        session_id=sample_session.id,
        format=ChatExportFormat.JSON,
        current_user=sample_user,
        usecase=mock_usecase,
        settings=settings,
    )

    mock_usecase.execute.assert_awaited_once()
    request = mock_usecase.execute.await_args[0][0]
    assert request.offset == 0
    assert request.limit is None
    assert request.order == "asc"
    assert request.max_media_total_bytes == settings.export.zip_max_media_total_bytes


@pytest.mark.asyncio
async def test_zip_export_passes_active_message_and_skipped_media_count_header(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
    image_message: ChatMessage,
) -> None:
    assert isinstance(image_message.parts[0], ImagePart)
    skipped_media_asset_id = image_message.parts[0].media_asset_id
    mock_usecase.execute.return_value = _response(
        sample_session,
        [image_message],
        [],
        [skipped_media_asset_id],
    )

    response = await export_chat_session_zip(
        session_id=sample_session.id,
        format=ChatExportFormat.JSON,
        active_message_id=image_message.id,
        current_user=sample_user,
        usecase=mock_usecase,
        settings=make_test_settings(),
    )

    assert response.headers["x-chat-export-skipped-media-count"] == "1"
    request = mock_usecase.execute.await_args[0][0]
    assert request.active_message_id == image_message.id


@pytest.mark.asyncio
async def test_multi_session_zip_export_scopes_each_document_and_media_to_session_and_shares_media_budget(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
    image_message: ChatMessage,
) -> None:
    assert sample_user.id is not None
    second_session = ChatSession(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        title="Second session",
        created_at=sample_session.created_at,
        last_activity=sample_session.last_activity,
    )
    second_message = make_text_message(
        MessageRole.USER,
        "second session",
        message_id=uuid.uuid4(),
        session_id=second_session.id,
        user_id=sample_user.id,
    )
    assert isinstance(image_message.parts[0], ImagePart)
    media_item = ExportedMediaItem(
        media_asset_id=image_message.parts[0].media_asset_id,
        relative_path=f"media/{image_message.parts[0].media_asset_id}_photo.png",
        content_type="image/png",
        data=b"fake-png-bytes",
        size_bytes=14,
    )
    mock_usecase.execute.side_effect = [
        _response(sample_session, [image_message], [media_item]),
        _response(second_session, [second_message], []),
    ]

    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_max_media_total_bytes": media_item.size_bytes})
    with patch(
        "filomesa.presentation.api.chat_export._build_chat_export_filename",
        return_value="chat-export-2024-12-31T23-59-58.zip",
    ) as build_filename:
        response = await export_chat_sessions_zip(
            body=ExportSessionsZipRequest(session_ids=[sample_session.id, second_session.id]),
            format=ChatExportFormat.JSON,
            current_user=sample_user,
            usecase=mock_usecase,
            settings=settings,
        )

    first_prefix = f"session_{sample_session.id}"
    second_prefix = f"session_{second_session.id}"
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        assert set(archive.namelist()) == {
            f"{first_prefix}/chat.json",
            f"{first_prefix}/{media_item.relative_path}",
            f"{second_prefix}/chat.json",
        }
        first_document = json.loads(archive.read(f"{first_prefix}/chat.json"))
        assert first_document["messages"][0]["parts"][0]["export_relative_path"] == (
            f"{first_prefix}/{media_item.relative_path}"
        )

    assert response.headers["content-disposition"] == 'attachment; filename="chat-export-2024-12-31T23-59-58.zip"'
    build_filename.assert_called_once_with()
    assert response.headers["x-chat-export-skipped-media-count"] == "0"
    assert [call.args[0].session_id for call in mock_usecase.execute.await_args_list] == [
        sample_session.id,
        second_session.id,
    ]
    assert [call.args[0].max_media_total_bytes for call in mock_usecase.execute.await_args_list] == [
        media_item.size_bytes,
        0,
    ]


@pytest.mark.asyncio
async def test_multi_session_zip_export_rejects_configured_session_limit(
    mock_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
) -> None:
    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_max_sessions": 1})

    with pytest.raises(AppException) as exc_info:
        await export_chat_sessions_zip(
            body=ExportSessionsZipRequest(session_ids=[sample_session.id, uuid.uuid4()]),
            format=ChatExportFormat.JSON,
            current_user=sample_user,
            usecase=mock_usecase,
            settings=settings,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    mock_usecase.execute.assert_not_awaited()
