"""Tests for the chat ZIP import endpoint."""

import io
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.api.chat_import import import_chat_session_zip, import_chat_session_zip_temporary
from filomesa.presentation.schemas.responses.chat import ImagePartResponse, TemporaryChatImportResponse
from filomesa.usecase.export.import_chat_with_media import (
    ImportChatWithMediaUseCase,
    ImportChatWithMediaUseCaseResponse,
)
from filomesa.usecase.export.import_temporary_chat_with_media import (
    ImportTemporaryChatWithMediaUseCase,
    TemporaryImportChatWithMediaUseCaseResponse,
)
from tests.settings_factory import make_test_settings


@pytest.mark.asyncio
async def test_zip_import_endpoint_passes_archive_and_maps_response(sample_user: User) -> None:
    assert sample_user.id is not None
    now = datetime.now(UTC)
    session = ChatSession(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        title="Imported",
        created_at=now,
        last_activity=now,
    )
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
        session_id=session.id,
        user_id=sample_user.id,
        created_at=now,
    )
    usecase = AsyncMock(spec=ImportChatWithMediaUseCase)
    usecase.execute.return_value = ImportChatWithMediaUseCaseResponse(
        media_part_metadata={},
        session=session,
        saved_messages=[message],
        skipped_media_asset_ids=[],
    )
    archive_data = b"portable-chat-zip"

    response = await import_chat_session_zip(
        file=UploadFile(file=io.BytesIO(archive_data), filename="chat.zip"),
        current_user=sample_user,
        usecase=usecase,
        settings=make_test_settings(),
    )

    assert response.session.id == session.id
    assert response.saved_message_count == 1
    request = usecase.execute.await_args.args[0]
    assert request.user_id == sample_user.id
    assert request.zip_data == archive_data


@pytest.mark.asyncio
async def test_zip_import_rejects_empty_upload_as_invalid_format(sample_user: User) -> None:
    usecase = AsyncMock(spec=ImportChatWithMediaUseCase)
    usecase.execute.side_effect = AppException(ChatErrorCode.IMPORT_INVALID_FORMAT)

    with pytest.raises(AppException) as exc_info:
        await import_chat_session_zip(
            file=UploadFile(file=io.BytesIO(b""), filename="empty.zip"),
            current_user=sample_user,
            usecase=usecase,
            settings=make_test_settings(),
        )

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_INVALID_FORMAT
    usecase.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_zip_import_rejects_archive_above_configured_upload_limit(sample_user: User) -> None:
    usecase = AsyncMock(spec=ImportChatWithMediaUseCase)
    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_import_max_archive_bytes": 3})

    with pytest.raises(AppException) as exc_info:
        await import_chat_session_zip(
            file=UploadFile(file=io.BytesIO(b"1234"), filename="large.zip"),
            current_user=sample_user,
            usecase=usecase,
            settings=settings,
        )

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_FILE_TOO_LARGE
    usecase.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_temporary_zip_import_maps_title_and_messages_without_session(sample_user: User) -> None:
    assert sample_user.id is not None
    now = datetime.now(UTC)
    asset_id = uuid.uuid4()
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            ImagePart(type=ContentPartType.IMAGE, media_type="image/avif", media_asset_id=asset_id),
            TextPart(type=ContentPartType.TEXT, text="temporary"),
        ],
        created_at=now,
    )
    usecase = AsyncMock(spec=ImportTemporaryChatWithMediaUseCase)
    usecase.execute.return_value = TemporaryImportChatWithMediaUseCaseResponse(
        title="Imported temporary",
        messages=[message],
        media_part_metadata={asset_id: MediaAssetPartMetadata(filename="photo.png", original_size_bytes=7)},
    )
    archive_data = b"portable-chat-zip"

    response = await import_chat_session_zip_temporary(
        file=UploadFile(file=io.BytesIO(archive_data), filename="chat.zip"),
        current_user=sample_user,
        usecase=usecase,
        settings=make_test_settings(),
    )

    assert isinstance(response, TemporaryChatImportResponse)
    assert set(TemporaryChatImportResponse.model_fields) == {"title", "messages"}
    assert response.title == "Imported temporary"
    assert len(response.messages) == 1
    assert response.messages[0].id == message.id
    image = response.messages[0].parts[0]
    assert isinstance(image, ImagePartResponse)
    assert image.filename == "photo.png"
    assert image.original_size_bytes == 7
    assert not hasattr(response, "session")
    request = usecase.execute.await_args.args[0]
    assert request.user_id == sample_user.id
    assert request.zip_data == archive_data


@pytest.mark.asyncio
async def test_temporary_zip_import_rejects_archive_above_configured_upload_limit(sample_user: User) -> None:
    usecase = AsyncMock(spec=ImportTemporaryChatWithMediaUseCase)
    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_import_max_archive_bytes": 3})

    with pytest.raises(AppException) as exc_info:
        await import_chat_session_zip_temporary(
            file=UploadFile(file=io.BytesIO(b"1234"), filename="large.zip"),
            current_user=sample_user,
            usecase=usecase,
            settings=settings,
        )

    assert exc_info.value.error_code == ChatErrorCode.IMPORT_FILE_TOO_LARGE
    usecase.execute.assert_not_awaited()
