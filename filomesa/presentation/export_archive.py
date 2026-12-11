"""Portable chat document to ZIP serialization for whole-account exports."""

from __future__ import annotations

import asyncio

from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.mappers import (
    build_chat_message_response_list,
    build_chat_session_response,
    build_workflow_execution_log_entry_response,
)
from filomesa.presentation.schemas.export import ChatPortableDocument, ExportInfo
from filomesa.presentation.schemas.responses.chat import (
    ChatMessageResponse,
    DocumentPartResponse,
    ImagePartResponse,
    InputAudioPartResponse,
    OutputAudioPartResponse,
)
from filomesa.presentation.schemas.responses.workflow import ListWorkflowExecutionLogsResponse
from filomesa.presentation.toml_export import format_toml_with_multiline_strings
from filomesa.usecase.export.export_chat_with_media import ExportChatWithMediaUseCaseResponse, ExportedMediaItem

_CHAT_FILENAME_BY_FORMAT = {ChatExportFormat.JSON: "chat.json", ChatExportFormat.TOML: "chat.toml"}


def _stamp_paths(messages: list[ChatMessageResponse], media_items: list[ExportedMediaItem]) -> None:
    paths = {item.media_asset_id: item.relative_path for item in media_items}
    for message in messages:
        for part in message.parts:
            if isinstance(
                part, (ImagePartResponse, InputAudioPartResponse, OutputAudioPartResponse, DocumentPartResponse)
            ):
                part.export_relative_path = paths.get(part.media_asset_id)


async def _build_portable_document(
    result: ExportChatWithMediaUseCaseResponse,
    media_items: list[ExportedMediaItem],
) -> ChatPortableDocument:
    messages = await build_chat_message_response_list(result.history.messages, result.history.media_part_metadata)
    document = ChatPortableDocument(
        export_info=ExportInfo(exported_at=result.history.exported_at),
        session=build_chat_session_response(result.history.session),
        messages=messages,
        total_count=result.history.total_count,
        workflow_execution_history=ListWorkflowExecutionLogsResponse(
            entries=[
                build_workflow_execution_log_entry_response(entry)
                for entry in result.history.workflow_execution_entries
            ],
            next_cursor=result.history.workflow_execution_next_cursor,
        ),
    )
    _stamp_paths(document.messages, media_items)
    return document


async def write_whole_account_session(
    *, session_id: SessionId, format: ChatExportFormat, result: ExportChatWithMediaUseCaseResponse
) -> list[tuple[str, bytes]]:
    """Serialize one session to entries already scoped under its ZIP directory."""
    media_items = [
        item.model_copy(update={"relative_path": f"session_{session_id}/{item.relative_path}"})
        for item in result.media_items
    ]
    document = await _build_portable_document(result, media_items)
    payload = await asyncio.to_thread(_serialize_document, document, format)
    return [
        (f"session_{session_id}/{_CHAT_FILENAME_BY_FORMAT[format]}", payload),
        *((item.relative_path, item.data) for item in media_items),
    ]


def _serialize_document(document: ChatPortableDocument, format: ChatExportFormat) -> bytes:
    if format is ChatExportFormat.TOML:
        return format_toml_with_multiline_strings(document.model_dump(mode="json")).encode("utf-8")
    return document.model_dump_json().encode("utf-8")
