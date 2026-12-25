"""Use case for reading the generation statistics of a chat session."""

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session_statistics import ChatSessionStatistics
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetChatSessionStatisticsUseCaseRequest(UseCaseRequest):
    """Request for reading owner-scoped session statistics."""

    session_id: SessionId
    user_id: UserId


class GetChatSessionStatisticsUseCaseResponse(UseCaseResponse):
    """Statistics of an owner-scoped chat session."""

    statistics: ChatSessionStatistics


class GetChatSessionStatisticsUseCase(
    BaseUseCase[GetChatSessionStatisticsUseCaseRequest, GetChatSessionStatisticsUseCaseResponse]
):
    """Aggregate the saved messages of a session at read time; nothing is stored or cached."""

    def __init__(self, uow: UnitOfWorkInterface):
        self._uow = uow

    async def execute(self, request: GetChatSessionStatisticsUseCaseRequest) -> GetChatSessionStatisticsUseCaseResponse:
        async with self._uow:
            await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
                not_found_message=f"Chat session {request.session_id} not found",
            )
            messages = await self._uow.chat_message_list.list_session_messages(
                request.session_id, offset=0, limit=None, order="asc"
            )
        return GetChatSessionStatisticsUseCaseResponse(statistics=ChatSessionStatistics.from_messages(messages))
