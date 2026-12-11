"""Use case for reading chat session metadata."""

from filomesa.domain.repositories.chat_session_query import ChatSessionQueryRepositoryInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetChatSessionMetadataUseCaseRequest(UseCaseRequest):
    """Request for reading an owner-scoped chat session."""

    session_id: SessionId
    user_id: UserId


class GetChatSessionMetadataUseCaseResponse(UseCaseResponse):
    """Response for reading an owner-scoped chat session."""

    session: ChatSession


class GetChatSessionMetadataUseCase(
    BaseUseCase[GetChatSessionMetadataUseCaseRequest, GetChatSessionMetadataUseCaseResponse]
):
    """Read canonical chat session metadata without loading messages."""

    def __init__(self, chat_session_query: ChatSessionQueryRepositoryInterface):
        self._chat_session_query = chat_session_query

    async def execute(self, request: GetChatSessionMetadataUseCaseRequest) -> GetChatSessionMetadataUseCaseResponse:
        session = await get_session_for_user(
            self._chat_session_query,
            request.session_id,
            request.user_id,
            not_found_message=f"Chat session {request.session_id} not found",
        )
        return GetChatSessionMetadataUseCaseResponse(session=session)
