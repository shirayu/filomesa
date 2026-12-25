from fastapi import Depends, Query, Response

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_delete_chat_session_usecase,
    get_get_chat_history_usecase,
    get_get_chat_session_metadata_usecase,
    get_get_chat_session_statistics_usecase,
    get_search_all_chat_messages_usecase,
    get_search_chat_messages_usecase,
)
from filomesa.presentation.mappers import (
    build_chat_message_response_list,
    build_chat_session_response,
    build_cross_session_search_result,
    build_search_chat_message_result_list,
    build_workflow_execution_log_entry_response,
)
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.export import ChatPortableDocument, ExportInfo
from filomesa.presentation.schemas.requests.chat import (
    SearchAllChatMessagesRequest,
    SearchChatMessagesRequest,
)
from filomesa.presentation.schemas.responses.chat import (
    ChatSessionResponse,
    ChatSessionStatisticsResponse,
    CrossSessionSearchChatMessagesResponse,
    DeleteChatSessionResponse,
    SearchChatMessagesResponse,
)
from filomesa.presentation.schemas.responses.workflow import ListWorkflowExecutionLogsResponse
from filomesa.presentation.toml_export import format_toml_with_multiline_strings
from filomesa.usecase.chat.delete_chat_session import (
    DeleteChatSessionUseCase,
    DeleteChatSessionUseCaseRequest,
)
from filomesa.usecase.chat.get_chat_history import (
    GetChatHistoryUseCase,
    GetChatHistoryUseCaseRequest,
)
from filomesa.usecase.chat.get_chat_session_metadata import (
    GetChatSessionMetadataUseCase,
    GetChatSessionMetadataUseCaseRequest,
)
from filomesa.usecase.chat.get_chat_session_statistics import (
    GetChatSessionStatisticsUseCase,
    GetChatSessionStatisticsUseCaseRequest,
)
from filomesa.usecase.chat.search_all_chat_messages import (
    SearchAllChatMessagesUseCase,
    SearchAllChatMessagesUseCaseRequest,
)
from filomesa.usecase.chat.search_chat_messages import (
    SearchChatMessagesUseCase,
    SearchChatMessagesUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.post(
    APIRoute.CHAT_SESSIONS_SEARCH,
    response_model=CrossSessionSearchChatMessagesResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def search_all_chat_messages(
    search_request: SearchAllChatMessagesRequest,
    current_user: User = Depends(get_current_user),
    usecase: SearchAllChatMessagesUseCase = Depends(get_search_all_chat_messages_usecase),
):
    """Search message content and session titles across all sessions owned by the current user."""
    assert current_user.id is not None
    result = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(
            user_id=current_user.id,
            query=search_request.q,
            role=search_request.role,
            offset=search_request.offset,
            limit=search_request.limit,
        )
    )
    results = [await build_cross_session_search_result(item, result.media_part_metadata) for item in result.results]
    return CrossSessionSearchChatMessagesResponse(
        results=results,
        total_count=result.total_count,
        offset=search_request.offset,
        limit=search_request.limit,
    )


@router.get(
    APIRoute.CHAT_SESSION_METADATA,
    response_model=ChatSessionResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def get_chat_session_metadata(
    session_id: SessionId,
    current_user: User = Depends(get_current_user),
    usecase: GetChatSessionMetadataUseCase = Depends(get_get_chat_session_metadata_usecase),
):
    """Get canonical chat session metadata without loading messages."""
    assert current_user.id is not None
    request = GetChatSessionMetadataUseCaseRequest(
        session_id=session_id,
        user_id=current_user.id,
    )
    result = await usecase.execute(request)
    return build_chat_session_response(result.session)


@router.get(
    APIRoute.CHAT_SESSION_STATISTICS,
    response_model=ChatSessionStatisticsResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def get_chat_session_statistics(
    session_id: SessionId,
    current_user: User = Depends(get_current_user),
    usecase: GetChatSessionStatisticsUseCase = Depends(get_get_chat_session_statistics_usecase),
):
    """Get totals over the generations every branch of a session currently holds."""
    assert current_user.id is not None
    request = GetChatSessionStatisticsUseCaseRequest(session_id=session_id, user_id=current_user.id)
    result = await usecase.execute(request)
    return ChatSessionStatisticsResponse.model_validate(result.statistics, from_attributes=True)


@router.get(
    APIRoute.CHAT_SESSION_EXPORT,
    response_model=ChatPortableDocument,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def export_chat_session(
    session_id: SessionId,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
    format: ChatExportFormat = Query(default=ChatExportFormat.JSON),
    active_message_id: MessageId | None = None,
    current_user: User = Depends(get_current_user),
    usecase: GetChatHistoryUseCase = Depends(get_get_chat_history_usecase),
) -> ChatPortableDocument | Response:
    """Export a portable chat document for a specific session."""
    assert current_user.id is not None
    request = GetChatHistoryUseCaseRequest(
        session_id=session_id,
        user_id=current_user.id,
        offset=0 if format == ChatExportFormat.TOML else offset,
        limit=None if format == ChatExportFormat.TOML else limit,
        order=order,
        active_message_id=active_message_id,
    )
    result = await usecase.execute(request)

    messages = await build_chat_message_response_list(result.messages, result.media_part_metadata)

    document = ChatPortableDocument(
        export_info=ExportInfo(exported_at=result.exported_at),
        session=build_chat_session_response(result.session),
        messages=messages,
        total_count=result.total_count,
        workflow_execution_history=ListWorkflowExecutionLogsResponse(
            entries=[build_workflow_execution_log_entry_response(entry) for entry in result.workflow_execution_entries],
            next_cursor=result.workflow_execution_next_cursor,
        ),
    )

    if format == ChatExportFormat.TOML:
        toml_string = format_toml_with_multiline_strings(document.model_dump(mode="json"))
        return Response(content=toml_string, media_type="application/toml")

    return document


@router.post(
    APIRoute.CHAT_SESSION_SEARCH,
    response_model=SearchChatMessagesResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def search_chat_messages(
    session_id: SessionId,
    search_request: SearchChatMessagesRequest,
    current_user: User = Depends(get_current_user),
    usecase: SearchChatMessagesUseCase = Depends(get_search_chat_messages_usecase),
):
    """Search messages in a chat session by content or session title."""
    assert current_user.id is not None
    request = SearchChatMessagesUseCaseRequest(
        session_id=session_id,
        user_id=current_user.id,
        query=search_request.q,
        role=search_request.role,
        target=search_request.target,
        offset=search_request.offset,
        limit=search_request.limit,
    )
    result = await usecase.execute(request)

    results = await build_search_chat_message_result_list(result.messages, result.media_part_metadata)

    return SearchChatMessagesResponse(
        results=results,
        total_count=result.total_count,
        offset=request.offset,
        limit=request.limit,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_DELETE,
    response_model=DeleteChatSessionResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def delete_chat_session(
    session_id: SessionId,
    expected_revision: SessionRevision,
    current_user: User = Depends(get_current_user),
    usecase: DeleteChatSessionUseCase = Depends(get_delete_chat_session_usecase),
):
    """Delete a chat session."""
    assert current_user.id is not None
    request = DeleteChatSessionUseCaseRequest(
        session_id=session_id,
        user_id=current_user.id,
        expected_revision=expected_revision,
    )
    result = await usecase.execute(request)

    return DeleteChatSessionResponse(success=result.success)
