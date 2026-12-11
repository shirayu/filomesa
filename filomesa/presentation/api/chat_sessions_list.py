from fastapi import Depends, Query

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_session import ChatSessionSort
from filomesa.domain.value_objects.identifiers import SessionId, WireModelId
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_list_chat_sessions_usecase,
    get_update_chat_session_title_usecase,
)
from filomesa.presentation.mappers import (
    build_chat_session_response,
    build_chat_session_response_list,
)
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.chat import (
    UpdateChatSessionTitleRequest,
)
from filomesa.presentation.schemas.responses.chat import (
    ChatSessionListResponse,
    UpdateChatSessionTitleResponse,
)
from filomesa.usecase.chat import (
    UpdateChatSessionTitleUseCase,
    UpdateChatSessionTitleUseCaseRequest,
)
from filomesa.usecase.chat.list_chat_sessions import (
    ListChatSessionsUseCase,
    ListChatSessionsUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.get(
    APIRoute.CHAT_SESSIONS,
    response_model=ChatSessionListResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_chat_sessions(
    page: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    title_query: str | None = None,
    model_id: WireModelId | None = None,
    sort: ChatSessionSort = ChatSessionSort.LAST_ACTIVITY_DESC,
    current_user: User = Depends(get_current_user),
    usecase: ListChatSessionsUseCase = Depends(get_list_chat_sessions_usecase),
):
    """List chat sessions for the current user."""
    assert current_user.id is not None
    request = ListChatSessionsUseCaseRequest(
        user_id=current_user.id,
        page=page,
        limit=limit,
        title_query=title_query,
        model_id=model_id,
        sort=sort,
    )
    result = await usecase.execute(request)

    sessions = build_chat_session_response_list(result.sessions)

    return ChatSessionListResponse(
        sessions=sessions,
        page=result.page,
        limit=result.limit,
        has_more=result.has_more,
        next_page=result.next_page,
        total_count=result.total_count,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.SESSION_TITLE,
    response_model=UpdateChatSessionTitleResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def update_chat_session_title(
    session_id: SessionId,
    request: UpdateChatSessionTitleRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateChatSessionTitleUseCase = Depends(get_update_chat_session_title_usecase),
):
    """Update chat session title."""
    assert current_user.id is not None
    usecase_request = UpdateChatSessionTitleUseCaseRequest(
        session_id=session_id,
        user_id=current_user.id,
        title=request.title,
        expected_revision=request.expected_revision,
    )
    result = await usecase.execute(usecase_request)
    return UpdateChatSessionTitleResponse(
        session=build_chat_session_response(result.session),
    )
