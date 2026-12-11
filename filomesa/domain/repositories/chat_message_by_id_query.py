"""Chat message by ID query repository interface for single message retrieval.

This interface provides a minimal interface for getting a single message by ID,
following the Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.identifiers import MessageId, SessionId


@runtime_checkable
class ChatMessageByIdQueryRepositoryInterface(Protocol):
    """Interface for single message retrieval by ID.

    This minimal interface is designed for UseCases that only need to
    retrieve a single message by its ID, following ISP principles.
    """

    async def get_message_by_id(self, message_id: MessageId) -> ChatMessage | None:
        """Get a chat message by ID for internal/admin/uniqueness paths.

        Args:
            message_id: The message ID to retrieve

        Returns:
            The chat message if found, None otherwise
        """
        ...  # pragma: no cover

    async def get_message_in_session(self, session_id: SessionId, message_id: MessageId) -> ChatMessage | None:
        """Get a chat message scoped to a verified session."""
        ...  # pragma: no cover

    async def get_descendant_message_ids(self, session_id: SessionId, message_id: MessageId) -> list[MessageId]:
        """Get all descendant message IDs within the verified session scope.

        Both the base and recursive traversal steps must carry session_id so that
        a cross-session parent-child row cannot enter the result.
        """
        ...  # pragma: no cover

    async def list_sibling_message_ids_in_session(
        self,
        session_id: SessionId,
        parent_message_id: MessageId | None,
    ) -> list[MessageId]:
        """List canonical sibling roots for one parent inside a verified session."""
        ...  # pragma: no cover
