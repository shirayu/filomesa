"""Chat message command repository interface for write operations.

This interface provides chat message modification operations following CQRS pattern
and Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.durable_settlement_contract import SettledGraphSelection
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.domain.value_objects.media_object_key import MediaObjectKey


class DeletedMessageGraph(BaseModel):
    """Canonical roots and descendants removed by one graph command."""

    model_config = ConfigDict(frozen=True)

    root_message_ids: tuple[MessageId, ...]
    descendant_message_ids: tuple[MessageId, ...]
    media_keys: tuple[MediaObjectKey, ...] = ()


@runtime_checkable
class ChatMessageCommandRepositoryInterface(Protocol):
    """Interface for chat message write operations.

    This interface is designed for UseCases that need to modify message data,
    following CQRS and ISP principles.

    Note: These operations should respect the DDD aggregate pattern where
    ChatSession is the aggregate root.
    """

    async def add_session_message(self, session_id: SessionId, message: ChatMessage) -> ChatMessage:
        """Add a message to a chat session (aggregate root operation).

        Args:
            session_id: ID of the session (aggregate root)
            message: Message to add

        Returns:
            Created message entity
        """
        ...  # pragma: no cover

    async def remove_session_message(self, session_id: SessionId, message_id: MessageId) -> bool:
        """Remove a message from a chat session (aggregate root operation).

        Args:
            session_id: ID of the session (aggregate root)
            message_id: ID of the message to remove

        Returns:
            True if deletion successful, False otherwise
        """
        ...  # pragma: no cover

    async def remove_session_messages(
        self,
        session_id: SessionId,
        message_ids: tuple[MessageId, ...],
    ) -> DeletedMessageGraph:
        """Remove multiple messages and their descendants from a chat session as one graph mutation.

        Callers must verify every id exists and belongs to the session before calling this,
        the same precondition the single-message remove_session_message path requires of its usecase.

        Args:
            session_id: ID of the session (aggregate root)
            message_ids: IDs of the top-level messages to remove, together with all descendants

        Returns:
            Canonical roots and unique descendants actually removed.
        """
        ...  # pragma: no cover

    async def remove_settled_session_message_graph(
        self,
        session_id: SessionId,
        message_ids: tuple[MessageId, ...],
        expected_revision: SessionRevision,
        next_revision: SessionRevision,
        selection: SettledGraphSelection,
    ) -> DeletedMessageGraph:
        """Stage a valid settlement, then remove roots and descendants."""
        ...  # pragma: no cover
