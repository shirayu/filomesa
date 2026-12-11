"""Chat session command repository interface for write operations.

This interface provides chat session modification operations following CQRS pattern
and Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import ActionId, MessageId, SessionId, SessionRevision, UserId


@runtime_checkable
class ChatSessionCommandRepositoryInterface(Protocol):
    """Interface for chat session write operations.

    This interface is designed for UseCases that need to modify session data,
    following CQRS and ISP principles.
    """

    async def create_session(self, session: ChatSession) -> ChatSession:
        """Create a new chat session."""
        ...  # pragma: no cover

    async def update_session(self, session: ChatSession) -> ChatSession:
        """Update chat session information."""
        ...  # pragma: no cover

    async def update_session_for_user(
        self,
        session: ChatSession,
        user_id: UserId,
        expected_revision: SessionRevision,
    ) -> ChatSession | None:
        """Update an owner-scoped session if its revision matches."""
        ...  # pragma: no cover

    async def delete_session(self, session_id: SessionId) -> bool:
        """Delete a chat session."""
        ...  # pragma: no cover

    async def delete_session_for_user(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
    ) -> bool:
        """Delete an owner-scoped session if its revision matches."""
        ...  # pragma: no cover

    async def bump_session_revision_for_user(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
    ) -> ChatSession | None:
        """Increment an owner-scoped session revision if it matches."""
        ...  # pragma: no cover

    async def bump_session_revision_for_durable_action(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
        action_id: ActionId,
    ) -> ChatSession | None:
        """Increment a session revision for the matching active durable action."""
        ...  # pragma: no cover

    async def initialize_session_runtime_selection(
        self,
        session_id: SessionId,
        selected_message_id: MessageId,
    ) -> None:
        """Set the initial settled runtime selection for a newly created session."""
        ...  # pragma: no cover

    async def settle_session_runtime_leaf(
        self,
        session_id: SessionId,
        expected_revision: SessionRevision,
        next_revision: SessionRevision,
        selected_message_id: MessageId,
    ) -> None:
        """Advance settled runtime history after a non-durable message graph save."""
        ...  # pragma: no cover
