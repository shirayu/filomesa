"""Chat message list repository interface for listing session messages.

This interface provides a focused interface for UseCases that only need to list
chat messages, following Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.identifiers import SessionId


@runtime_checkable
class ChatMessageListRepositoryInterface(Protocol):
    """Interface for listing chat messages in a session.

    This interface is designed for UseCases that only need to list session messages,
    following Interface Segregation Principle (ISP).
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
