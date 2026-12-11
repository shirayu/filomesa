"""Use case for listing chat sessions."""

from pydantic import field_validator

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionSort
from filomesa.domain.value_objects.identifiers import UserId, WireModelId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ListChatSessionsUseCaseRequest(UseCaseRequest):
    """Request for listing chat sessions."""

    user_id: UserId
    page: int = 0
    limit: int = PaginationSettings.DEFAULT_CHAT_SESSION_PAGE_LIMIT
    title_query: str | None = None
    model_id: WireModelId | None = None
    sort: ChatSessionSort = ChatSessionSort.LAST_ACTIVITY_DESC

    @field_validator("title_query")
    @classmethod
    def normalize_title_query(cls, value: str | None) -> str | None:
        """Treat whitespace-only title filters as absent."""
        normalized = value.strip() if value is not None else None
        return normalized or None


class ListChatSessionsUseCaseResponse(UseCaseResponse):
    """Response for listing chat sessions."""

    sessions: list[ChatSession]
    page: int
    limit: int
    has_more: bool
    next_page: int | None
    total_count: int


class ListChatSessionsUseCase(BaseUseCase[ListChatSessionsUseCaseRequest, ListChatSessionsUseCaseResponse]):
    """Use case for listing chat sessions.

    Handles the complete business workflow for listing chat sessions:
    1. Calculates offset based on page and limit
    2. Retrieves sessions for the user with pagination
    3. Returns the sessions with pagination metadata
    """

    def __init__(self, uow: UnitOfWorkInterface):
        """Initialize with required repositories."""
        self._uow = uow

    async def execute(self, request: ListChatSessionsUseCaseRequest) -> ListChatSessionsUseCaseResponse:
        """Execute the list chat sessions use case.

        Args:
            request: The list chat sessions request

        Returns:
            The list chat sessions response with sessions and pagination

        Raises:
            AppException: If retrieval fails
        """
        offset = request.page * request.limit
        async with self._uow:
            sessions = await self._uow.chat_session_list_query.list_user_sessions(
                user_id=request.user_id,
                offset=offset,
                limit=request.limit,
                title_query=request.title_query,
                model_id=request.model_id,
                sort=request.sort,
            )
            total_count = await self._uow.chat_session_list_query.count_user_sessions(
                user_id=request.user_id,
                title_query=request.title_query,
                model_id=request.model_id,
            )
        has_more = offset + len(sessions) < total_count

        return ListChatSessionsUseCaseResponse(
            sessions=sessions,
            page=request.page,
            limit=request.limit,
            has_more=has_more,
            next_page=request.page + 1 if has_more else None,
            total_count=total_count,
        )
