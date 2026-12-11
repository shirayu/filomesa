"""Create, import, and replace chat session endpoints."""

from fastapi import Depends

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_session_save import execute_create_session_save
from filomesa.presentation.constants import APIPrefix, APITag
from filomesa.presentation.dependencies.usecase_dependencies import get_save_chat_messages_usecase
from filomesa.presentation.mappers import (
    build_chat_message_response_list,
    build_chat_session_response,
    build_domain_messages,
)
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.export import ChatPortableImportRequest
from filomesa.presentation.schemas.requests.chat import CreateChatSessionRequest, UpdateChatSessionMessagesRequest
from filomesa.presentation.schemas.responses.chat import SaveChatSessionResponse
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedSessionCreateIntent,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_CREATE,
    response_model=SaveChatSessionResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def save_chat_session(
    request: CreateChatSessionRequest,
    current_user: User = Depends(get_current_user),
    usecase: SaveChatMessagesUseCase = Depends(get_save_chat_messages_usecase),
):
    return await execute_create_session_save(
        request=request,
        current_user=current_user,
        usecase=usecase,
        create_intent=PersistedSessionCreateIntent.SAVE,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_IMPORT,
    response_model=SaveChatSessionResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def import_chat_session(
    request: ChatPortableImportRequest,
    current_user: User = Depends(get_current_user),
    usecase: SaveChatMessagesUseCase = Depends(get_save_chat_messages_usecase),
):
    assert current_user.id is not None
    result = await usecase.execute(
        SaveChatMessagesUseCaseRequest(
            messages=build_domain_messages(request.messages),
            user_id=current_user.id,
            session_id=None,
            session_title=request.session.title,
            expected_revision=None,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API,
            create_intent=PersistedSessionCreateIntent.IMPORT,
        )
    )
    return SaveChatSessionResponse(
        session=build_chat_session_response(result.session),
        saved_message_count=len(result.saved_messages),
        saved_messages=await build_chat_message_response_list(result.saved_messages, result.media_part_metadata),
    )


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_REPLACE,
    response_model=SaveChatSessionResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def update_chat_session_messages(
    session_id: SessionId,
    request: UpdateChatSessionMessagesRequest,
    current_user: User = Depends(get_current_user),
    usecase: SaveChatMessagesUseCase = Depends(get_save_chat_messages_usecase),
):
    assert current_user.id is not None
    result = await usecase.execute(
        SaveChatMessagesUseCaseRequest(
            messages=build_domain_messages(request.messages),
            user_id=current_user.id,
            session_id=session_id,
            session_title=None,
            expected_revision=request.expected_revision,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        )
    )
    return SaveChatSessionResponse(
        session=build_chat_session_response(result.session),
        saved_message_count=len(result.saved_messages),
        saved_messages=await build_chat_message_response_list(result.saved_messages, result.media_part_metadata),
    )
