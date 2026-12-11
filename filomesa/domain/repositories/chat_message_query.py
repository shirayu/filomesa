"""Chat message query repository interface for read-only operations.

This interface provides chat message query operations following CQRS pattern
and Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.identifiers import MessageId, SessionId


@runtime_checkable
class ChatMessageQueryRepositoryInterface(Protocol):
    """Interface for chat message read-only operations.

    This interface is designed for UseCases that only need to query message data
    without modifying it, following CQRS and ISP principles.
    """

    async def list_session_messages(
        self,
        session_id: SessionId,
        offset: int,
        limit: int | None,
        order: str,  # "asc" or "desc"
    ) -> list[ChatMessage]:
        """List messages in a chat session. Set limit to None to retrieve all messages."""
        ...  # pragma: no cover

    async def get_message_by_id(self, message_id: MessageId) -> ChatMessage | None:
        """Get a chat message by ID for internal/admin/uniqueness paths."""
        ...  # pragma: no cover
