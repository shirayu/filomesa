"""Use case for searching message content and session titles across a user's sessions."""

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class SearchAllChatMessagesUseCaseRequest(UseCaseRequest):
    """Request for user-scoped message content and session title search."""

    user_id: UserId
    query: list[str]
    role: MessageRole | None = None
    offset: int = 0
    limit: int = PaginationSettings.DEFAULT_PAGE_SIZE


class SearchAllChatMessagesUseCaseResponse(UseCaseResponse):
    """Response for user-scoped message content and session title search."""

    results: list[CrossSessionChatMessageSearchResult]
    total_count: int
    media_part_metadata: MediaPartMetadataMap


class SearchAllChatMessagesUseCase(
    BaseUseCase[SearchAllChatMessagesUseCaseRequest, SearchAllChatMessagesUseCaseResponse]
):
    """Search content and session titles owned by the authenticated user, one hit per session."""

    def __init__(self, uow: UnitOfWorkInterface):
        self._uow = uow

    async def execute(self, request: SearchAllChatMessagesUseCaseRequest) -> SearchAllChatMessagesUseCaseResponse:
        query = [term.strip() for term in request.query if term.strip()]
        if not query:
            raise AppException(ChatErrorCode.SEARCH_QUERY_EMPTY, "Search query cannot be empty")
        try:
            async with self._uow:
                results = await self._uow.chat_message_search.search_user_messages(
                    user_id=request.user_id,
                    query=query,
                    role=request.role,
                    offset=request.offset,
                    limit=request.limit,
                )
                total_count = await self._uow.chat_message_search.count_user_search_results(
                    user_id=request.user_id,
                    query=query,
                    role=request.role,
                )
                media_part_metadata = await load_media_part_metadata(
                    self._uow, request.user_id, [item.message for item in results]
                )
        except AppException:
            raise
        except Exception as error:
            raise AppException(ChatErrorCode.SEARCH_FAILED, f"Failed to search messages: {error}") from error
        return SearchAllChatMessagesUseCaseResponse(
            results=results,
            total_count=total_count,
            media_part_metadata=media_part_metadata,
        )
