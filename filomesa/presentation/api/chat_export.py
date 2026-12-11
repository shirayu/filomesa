"""ZIP export of a single chat session with embedded media."""

from __future__ import annotations

import asyncio
import zipfile
from io import BytesIO

from fastapi import Depends, Query, Response

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ByteSize, MediaAssetId, MessageId, SessionId
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.infrastructure.config.models import Settings
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import (
    APIPrefix,
    APIRoute,
    APITag,
    _build_chat_export_filename,  # pyright: ignore[reportPrivateUsage]  # Shared presentation builder is owned by chat export endpoints.
)
from filomesa.presentation.dependencies.export_dependencies import get_export_chat_with_media_usecase
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.mappers import (
    build_chat_message_response_list,
    build_chat_session_response,
    build_workflow_execution_log_entry_response,
)
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.export import ChatPortableDocument, ExportInfo
from filomesa.presentation.schemas.requests.export import ExportSessionsZipRequest
from filomesa.presentation.schemas.responses.chat import (
    ChatMessageResponse,
    DocumentPartResponse,
    ImagePartResponse,
    InputAudioPartResponse,
    OutputAudioPartResponse,
)
from filomesa.presentation.schemas.responses.workflow import ListWorkflowExecutionLogsResponse
from filomesa.presentation.toml_export import format_toml_with_multiline_strings
from filomesa.usecase.export.export_chat_with_media import (
    ExportChatWithMediaUseCase,
    ExportChatWithMediaUseCaseRequest,
    ExportChatWithMediaUseCaseResponse,
    ExportedMediaItem,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])

CHAT_FILENAME_BY_FORMAT = {
    ChatExportFormat.JSON: "chat.json",
    ChatExportFormat.TOML: "chat.toml",
}
SKIPPED_MEDIA_COUNT_HEADER = "X-Chat-Export-Skipped-Media-Count"


def stamp_export_relative_paths(messages: list[ChatMessageResponse], media_items: list[ExportedMediaItem]) -> None:
    """Attach each media part's ZIP-relative path, keyed by media_asset_id.

    Shared with chat_export_temp.py's transient document builder.
    """
    export_relative_path_by_media_asset: dict[MediaAssetId, str] = {
        item.media_asset_id: item.relative_path for item in media_items
    }
    for message in messages:
        for part in message.parts:
            if not isinstance(
                part, (ImagePartResponse, InputAudioPartResponse, OutputAudioPartResponse, DocumentPartResponse)
            ):
                continue
            part.export_relative_path = export_relative_path_by_media_asset.get(part.media_asset_id)


def build_chat_bytes(document: ChatPortableDocument, format: ChatExportFormat) -> bytes:
    """Serialize a portable document to JSON or TOML bytes.

    Shared with chat_export_temp.py so both persisted and transient export
    routes reuse the same TOML/ZIP serialization logic.
    """
    if format == ChatExportFormat.TOML:
        return format_toml_with_multiline_strings(document.model_dump(mode="json")).encode("utf-8")
    return document.model_dump_json().encode("utf-8")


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
    stamp_export_relative_paths(document.messages, media_items)
    return document


def _prefix_media_items(session_id: SessionId, media_items: list[ExportedMediaItem]) -> list[ExportedMediaItem]:
    prefix = f"session_{session_id}/"
    return [item.model_copy(update={"relative_path": f"{prefix}{item.relative_path}"}) for item in media_items]


async def write_session_to_archive(
    *,
    session_id: SessionId,
    format: ChatExportFormat,
    result: ExportChatWithMediaUseCaseResponse,
    archive_prefix: str = "",
) -> list[tuple[str, bytes]]:
    media_items = result.media_items if not archive_prefix else _prefix_media_items(session_id, result.media_items)
    document = await _build_portable_document(result, media_items)
    chat_filename = f"{archive_prefix}{CHAT_FILENAME_BY_FORMAT[format]}"
    chat_bytes = await asyncio.to_thread(build_chat_bytes, document, format)
    return [(chat_filename, chat_bytes), *((item.relative_path, item.data) for item in media_items)]


def build_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


@router.get(
    APIRoute.CHAT_SESSION_EXPORT_ZIP,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def export_chat_session_zip(
    session_id: SessionId,
    format: ChatExportFormat = Query(default=ChatExportFormat.JSON),
    active_message_id: MessageId | None = None,
    current_user: User = Depends(get_current_user),
    usecase: ExportChatWithMediaUseCase = Depends(get_export_chat_with_media_usecase),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Export a session's portable chat document together with its media, as a ZIP archive."""
    assert current_user.id is not None
    result = await usecase.execute(
        ExportChatWithMediaUseCaseRequest(
            session_id=session_id,
            user_id=current_user.id,
            offset=0,
            limit=None,
            order="asc",
            active_message_id=active_message_id,
            max_media_total_bytes=settings.export.zip_max_media_total_bytes,
        )
    )

    entries = await write_session_to_archive(
        session_id=session_id,
        format=format,
        result=result,
    )

    filename = _build_chat_export_filename()
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        SKIPPED_MEDIA_COUNT_HEADER: str(len(result.skipped_media_asset_ids)),
    }
    return Response(
        content=await asyncio.to_thread(build_zip_bytes, entries), media_type="application/zip", headers=headers
    )


@router.post(
    APIRoute.CHAT_SESSIONS_EXPORT_ZIP,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def export_chat_sessions_zip(
    body: ExportSessionsZipRequest,
    format: ChatExportFormat = Query(default=ChatExportFormat.JSON),
    current_user: User = Depends(get_current_user),
    usecase: ExportChatWithMediaUseCase = Depends(get_export_chat_with_media_usecase),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Export multiple owned chat sessions as one synchronous ZIP archive."""
    assert current_user.id is not None
    if len(body.session_ids) > settings.export.zip_max_sessions:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"session_ids must contain at most {settings.export.zip_max_sessions} sessions",
        )

    skipped_media_count = 0
    remaining_media_total_bytes: ByteSize = settings.export.zip_max_media_total_bytes
    entries: list[tuple[str, bytes]] = []
    for session_id in body.session_ids:
        result = await usecase.execute(
            ExportChatWithMediaUseCaseRequest(
                session_id=session_id,
                user_id=current_user.id,
                offset=0,
                limit=None,
                order="asc",
                max_media_total_bytes=remaining_media_total_bytes,
            )
        )
        entries.extend(
            await write_session_to_archive(
                session_id=session_id,
                format=format,
                result=result,
                archive_prefix=f"session_{session_id}/",
            )
        )
        skipped_media_count += len(result.skipped_media_asset_ids)
        remaining_media_total_bytes = max(
            0,
            remaining_media_total_bytes - sum(item.size_bytes for item in result.media_items),
        )

    filename = _build_chat_export_filename()
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        SKIPPED_MEDIA_COUNT_HEADER: str(skipped_media_count),
    }
    return Response(
        content=await asyncio.to_thread(build_zip_bytes, entries), media_type="application/zip", headers=headers
    )
