"""Transient (unpersisted tempchat) export: direct document or media ZIP.

Sibling to chat_export.py, which owns the persisted-session export routes
and the shared TOML/ZIP serialization helpers this module reuses
(build_chat_bytes, stamp_export_relative_paths, CHAT_FILENAME_BY_FORMAT,
SKIPPED_MEDIA_COUNT_HEADER). Split into its own file, with its own router,
to keep both files under the backend-main line-count budget; registered
separately in router_registry.py under RouteRegistrationId.CHAT_SESSION_EXPORT_TEMP.
"""

from __future__ import annotations

import asyncio

from fastapi import Depends, Query, Response

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.infrastructure.config.models import Settings
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_export import (
    CHAT_FILENAME_BY_FORMAT,
    SKIPPED_MEDIA_COUNT_HEADER,
    build_chat_bytes,
    build_zip_bytes,
    stamp_export_relative_paths,
)
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.export_dependencies import get_export_temporary_chat_usecase
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.mappers import build_chat_message_response_list, build_chat_session_response
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.export import ChatPortableDocument, ExportInfo
from filomesa.presentation.schemas.requests.export import ExportTemporaryChatMessage, ExportTemporaryChatRequest
from filomesa.presentation.schemas.responses.workflow import ListWorkflowExecutionLogsResponse
from filomesa.usecase.export.export_temporary_chat import (
    ExportTemporaryChatUseCase,
    ExportTemporaryChatUseCaseRequest,
    ExportTemporaryChatUseCaseResponse,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


def _build_temporary_chat_message(item: ExportTemporaryChatMessage) -> ChatMessage:
    return ChatMessage(
        id=item.id,
        role=item.role,
        parts=item.parts,
        parent_chat_message_id=item.parent_chat_message_id,
        continuation_source_message_id=item.continuation_source_message_id,
        edited_source_message_id=item.edited_source_message_id,
        generation_request=item.generation_request,
        generation_result=item.generation_result,
        generation_telemetry=item.generation_telemetry,
        created_at=item.created_at,
    )


async def _build_temporary_portable_document(
    result: ExportTemporaryChatUseCaseResponse,
) -> ChatPortableDocument:
    messages = await build_chat_message_response_list(result.messages, result.media_part_metadata)
    document = ChatPortableDocument(
        export_info=ExportInfo(exported_at=result.exported_at),
        session=build_chat_session_response(result.session),
        messages=messages,
        total_count=len(messages),
        workflow_execution_history=ListWorkflowExecutionLogsResponse(entries=[], next_cursor=None),
    )
    stamp_export_relative_paths(document.messages, result.media_items)
    return document


@router.post(
    APIRoute.CHAT_SESSIONS_EXPORT_TEMP,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def export_temporary_chat(
    body: ExportTemporaryChatRequest,
    format: ChatExportFormat = Query(default=ChatExportFormat.JSON),
    include_media: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    usecase: ExportTemporaryChatUseCase = Depends(get_export_temporary_chat_usecase),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Export an unpersisted tempchat snapshot as a direct document or media ZIP.

    Read-only and additive: never persists the synthetic session/messages it
    builds, and never touches the existing persisted session export routes.
    """
    assert current_user.id is not None
    result = await usecase.execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=current_user.id,
            session_title=body.session_title,
            messages=[_build_temporary_chat_message(message) for message in body.messages],
            include_media=include_media,
            max_media_total_bytes=settings.export.zip_max_media_total_bytes,
        )
    )
    document = await _build_temporary_portable_document(result)
    chat_bytes = await asyncio.to_thread(build_chat_bytes, document, format)

    if not include_media:
        media_type = "application/json" if format == ChatExportFormat.JSON else "application/toml"
        return Response(content=chat_bytes, media_type=media_type)

    entries = [
        (CHAT_FILENAME_BY_FORMAT[format], chat_bytes),
        *((item.relative_path, item.data) for item in result.media_items),
    ]

    headers = {SKIPPED_MEDIA_COUNT_HEADER: str(len(result.skipped_media_asset_ids))}
    return Response(
        content=await asyncio.to_thread(build_zip_bytes, entries), media_type="application/zip", headers=headers
    )
