"""Chat session retention query repository interface."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.chat_session import ChatSession


@runtime_checkable
class ChatSessionRetentionQueryRepositoryInterface(Protocol):
    """Interface for retention-oriented chat session queries."""

    async def list_sessions_older_than(self, older_than: datetime, limit: int) -> list[ChatSession]:
        """List sessions whose last activity is older than the cutoff."""
        ...  # pragma: no cover
