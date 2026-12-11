"""Use case for searching chat messages."""

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class SearchChatMessagesUseCaseRequest(UseCaseRequest):
    """Request for searching chat messages."""

    session_id: SessionId
    user_id: UserId
    query: list[str]
    role: MessageRole | None = None
    target: MessageSearchTarget | None = None
    offset: int = 0
    limit: int = PaginationSettings.DEFAULT_PAGE_SIZE


class SearchChatMessagesUseCaseResponse(UseCaseResponse):
    """Response for searching chat messages."""

    messages: list[ChatMessage]
    total_count: int
    media_part_metadata: MediaPartMetadataMap


class SearchChatMessagesUseCase(BaseUseCase[SearchChatMessagesUseCaseRequest, SearchChatMessagesUseCaseResponse]):
    """Use case for searching chat messages.

    Handles the complete business workflow for searching messages:
    1. Validates search query is not empty
    2. Validates user has access to the session
    3. Searches messages by content or session title
    4. Returns matching messages with pagination
    """

    def __init__(
        self,
        uow: UnitOfWorkInterface,
    ):
        """Initialize with required repositories."""
        self._uow = uow

    async def execute(self, request: SearchChatMessagesUseCaseRequest) -> SearchChatMessagesUseCaseResponse:
        """Execute the search chat messages use case.

        Args:
            request: The search chat messages request

        Returns:
            The search chat messages response with matching messages

        Raises:
            AppException: If query is empty, session not found, or user doesn't have access
        """
        # Validate query is not empty
        if not request.query or len(request.query) == 0:
            raise AppException(ChatErrorCode.SEARCH_QUERY_EMPTY, "Search query cannot be empty")

        try:
            async with self._uow:
                await get_session_for_user(
                    self._uow.chat_session_query,
                    request.session_id,
                    request.user_id,
                    not_found_message=f"Chat session {request.session_id} not found",
                )
                messages = await self._uow.chat_message_search.search_session_messages(
                    session_id=request.session_id,
                    query=request.query,
                    role=request.role,
                    target=request.target,
                    offset=request.offset,
                    limit=request.limit,
                )
                total_count = await self._uow.chat_message_search.count_search_results(
                    session_id=request.session_id,
                    query=request.query,
                    role=request.role,
                    target=request.target,
                )
                media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, messages)

            return SearchChatMessagesUseCaseResponse(
                messages=messages,
                total_count=total_count,
                media_part_metadata=media_part_metadata,
            )
        except AppException:
            raise
        except Exception as e:
            raise AppException(ChatErrorCode.SEARCH_FAILED, f"Failed to search messages: {e}") from e
