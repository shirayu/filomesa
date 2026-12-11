"""Portable ZIP output for whole-account export sessions."""

import json
import tomllib
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.export_archive import write_whole_account_session
from filomesa.usecase.chat.get_chat_history import GetChatHistoryUseCaseResponse
from filomesa.usecase.export.export_chat_with_media import ExportChatWithMediaUseCaseResponse, ExportedMediaItem


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("export_format", "chat_filename"),
    [(ChatExportFormat.JSON, "chat.json"), (ChatExportFormat.TOML, "chat.toml")],
)
async def test_whole_account_session_archive_contains_document_and_scoped_media(
    export_format: ChatExportFormat, chat_filename: str
) -> None:
    session_id = uuid4()
    user_id = uuid4()
    media_asset_id = uuid4()
    message = ChatMessage(
        id=uuid4(),
        role=MessageRole.USER,
        parts=[
            TextPart(type=ContentPartType.TEXT, text="See attached image."),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=media_asset_id),
        ],
        session_id=session_id,
        user_id=user_id,
    )
    history = GetChatHistoryUseCaseResponse(
        media_part_metadata={media_asset_id: MediaAssetPartMetadata(filename="a.jpeg", original_size_bytes=4096)},
        exported_at=datetime(2026, 1, 2, tzinfo=UTC),
        session=ChatSession(id=session_id, user_id=user_id, title="Portable session"),
        messages=[message],
        total_count=1,
        workflow_execution_entries=[],
        workflow_execution_next_cursor=None,
    )
    result = ExportChatWithMediaUseCaseResponse(
        history=history,
        media_items=[
            ExportedMediaItem(
                media_asset_id=media_asset_id,
                relative_path="media/asset-image.png",
                content_type="image/png",
                data=b"image bytes",
                size_bytes=11,
            )
        ],
        skipped_media_asset_ids=[],
    )

    entries = await write_whole_account_session(session_id=session_id, format=export_format, result=result)

    expected_chat_path = f"session_{session_id}/{chat_filename}"
    expected_media_path = f"session_{session_id}/media/asset-image.png"
    assert [name for name, _ in entries] == [expected_chat_path, expected_media_path]
    assert entries[1][1] == b"image bytes"
    document_bytes = entries[0][1]
    document = (
        json.loads(document_bytes)
        if export_format is ChatExportFormat.JSON
        else tomllib.loads(document_bytes.decode("utf-8"))
    )
    assert document["session"]["title"] == "Portable session"
    assert document["total_count"] == 1
    image_part = document["messages"][0]["parts"][1]
    assert image_part["export_relative_path"] == expected_media_path
    assert image_part["filename"] == "a.jpeg"
    assert image_part["original_size_bytes"] == 4096


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("export_format", "chat_filename"),
    [(ChatExportFormat.JSON, "chat.json"), (ChatExportFormat.TOML, "chat.toml")],
)
async def test_whole_account_session_archive_serializes_unknown_asset_metadata_as_null_or_omitted(
    export_format: ChatExportFormat, chat_filename: str
) -> None:
    session_id = uuid4()
    user_id = uuid4()
    media_asset_id = uuid4()
    message = ChatMessage(
        id=uuid4(),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=media_asset_id)],
        session_id=session_id,
        user_id=user_id,
    )
    history = GetChatHistoryUseCaseResponse(
        media_part_metadata={media_asset_id: MediaAssetPartMetadata(filename=None, original_size_bytes=None)},
        exported_at=datetime(2026, 1, 2, tzinfo=UTC),
        session=ChatSession(id=session_id, user_id=user_id, title="Portable session"),
        messages=[message],
        total_count=1,
        workflow_execution_entries=[],
        workflow_execution_next_cursor=None,
    )
    result = ExportChatWithMediaUseCaseResponse(history=history, media_items=[], skipped_media_asset_ids=[])

    entries = await write_whole_account_session(session_id=session_id, format=export_format, result=result)

    document_bytes = dict(entries)[f"session_{session_id}/{chat_filename}"]
    document = (
        json.loads(document_bytes)
        if export_format is ChatExportFormat.JSON
        else tomllib.loads(document_bytes.decode("utf-8"))
    )
    image_part = document["messages"][0]["parts"][0]
    if export_format is ChatExportFormat.JSON:
        assert image_part["filename"] is None
        assert image_part["original_size_bytes"] is None
    else:
        assert "filename" not in image_part
        assert "original_size_bytes" not in image_part
