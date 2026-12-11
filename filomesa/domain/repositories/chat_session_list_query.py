"""Chat session list query repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionSort
from filomesa.domain.value_objects.identifiers import UserId, WireModelId


@runtime_checkable
class ChatSessionListQueryRepositoryInterface(Protocol):
    """Query interface for filtered and paginated session lists."""

    async def list_user_sessions(
        self,
        user_id: UserId,
        offset: int,
        limit: int,
        title_query: str | None = None,
        model_id: WireModelId | None = None,
        sort: ChatSessionSort = ChatSessionSort.LAST_ACTIVITY_DESC,
    ) -> list[ChatSession]:
        """List sessions for one user after applying list filters and sort."""
        ...  # pragma: no cover

    async def count_user_sessions(
        self,
        user_id: UserId,
        title_query: str | None = None,
        model_id: WireModelId | None = None,
    ) -> int:
        """Count sessions for one user after applying list filters."""
        ...  # pragma: no cover
