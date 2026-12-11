"""Chat message search query repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget


@runtime_checkable
class ChatMessageSearchQueryRepositoryInterface(Protocol):
    """Query interface for session-scoped and cross-session message search."""

    async def search_session_messages(
        self,
        session_id: SessionId,
        query: list[str],
        role: MessageRole | None = None,
        target: MessageSearchTarget | None = None,
        offset: int = 0,
        limit: int = PaginationSettings.DEFAULT_PAGE_SIZE,
    ) -> list[ChatMessage]:
        """Search messages in one session."""
        ...  # pragma: no cover

    async def count_search_results(
        self,
        session_id: SessionId,
        query: list[str],
        role: MessageRole | None = None,
        target: MessageSearchTarget | None = None,
    ) -> int:
        """Count session-scoped search results."""
        ...  # pragma: no cover

    async def search_user_messages(
        self,
        user_id: UserId,
        query: list[str],
        role: MessageRole | None = None,
        offset: int = 0,
        limit: int = PaginationSettings.DEFAULT_PAGE_SIZE,
    ) -> list[CrossSessionChatMessageSearchResult]:
        """Search message content and session titles across sessions owned by one user.

        Returns at most one representative hit per matching session.
        """
        ...  # pragma: no cover

    async def count_user_search_results(
        self,
        user_id: UserId,
        query: list[str],
        role: MessageRole | None = None,
    ) -> int:
        """Count matching sessions (one representative hit per session) for one user."""
        ...  # pragma: no cover
