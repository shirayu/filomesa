"""Chat ZIP import endpoint."""

from __future__ import annotations

from fastapi import Depends, File, UploadFile

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.models import Settings
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APITag
from filomesa.presentation.dependencies.export_dependencies import (
    get_import_chat_with_media_usecase,
    get_import_temporary_chat_with_media_usecase,
)
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.mappers import build_chat_message_response_list, build_chat_session_response
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.responses.chat import SaveChatSessionResponse, TemporaryChatImportResponse
from filomesa.usecase.export.import_chat_with_media import (
    ImportChatWithMediaUseCase,
    ImportChatWithMediaUseCaseRequest,
)
from filomesa.usecase.export.import_temporary_chat_with_media import (
    ImportTemporaryChatWithMediaUseCase,
    TemporaryImportChatWithMediaUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_IMPORT_ZIP,
    response_model=SaveChatSessionResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def import_chat_session_zip(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    usecase: ImportChatWithMediaUseCase = Depends(get_import_chat_with_media_usecase),
    settings: Settings = Depends(get_settings),
) -> SaveChatSessionResponse:
    """Import a backend-generated chat ZIP into a new session."""
    assert current_user.id is not None
    zip_data = await file.read(settings.export.zip_import_max_archive_bytes + 1)
    if len(zip_data) > settings.export.zip_import_max_archive_bytes:
        raise AppException(ChatErrorCode.IMPORT_FILE_TOO_LARGE, "The uploaded ZIP archive exceeds the size limit")
    result = await usecase.execute(
        ImportChatWithMediaUseCaseRequest(
            user_id=current_user.id,
            zip_data=zip_data,
        )
    )
    response = SaveChatSessionResponse(
        session=build_chat_session_response(result.session),
        saved_message_count=len(result.saved_messages),
        saved_messages=await build_chat_message_response_list(result.saved_messages, result.media_part_metadata),
    )
    return response


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_IMPORT_ZIP_TEMPORARY,
    response_model=TemporaryChatImportResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def import_chat_session_zip_temporary(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    usecase: ImportTemporaryChatWithMediaUseCase = Depends(get_import_temporary_chat_with_media_usecase),
    settings: Settings = Depends(get_settings),
) -> TemporaryChatImportResponse:
    """Import a ZIP archive into temporary chat state without creating a session."""
    assert current_user.id is not None
    zip_data = await file.read(settings.export.zip_import_max_archive_bytes + 1)
    if len(zip_data) > settings.export.zip_import_max_archive_bytes:
        raise AppException(ChatErrorCode.IMPORT_FILE_TOO_LARGE, "The uploaded ZIP archive exceeds the size limit")
    result = await usecase.execute(
        TemporaryImportChatWithMediaUseCaseRequest(
            user_id=current_user.id,
            zip_data=zip_data,
        )
    )
    return TemporaryChatImportResponse(
        title=result.title,
        messages=await build_chat_message_response_list(result.messages, result.media_part_metadata),
    )
