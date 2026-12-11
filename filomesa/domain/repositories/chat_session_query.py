"""Chat session query repository interface for read-only operations.

This interface provides chat session query operations following CQRS pattern
and Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import ChatImportSourceHash, SessionId, UserId


@runtime_checkable
class ChatSessionQueryRepositoryInterface(Protocol):
    """Interface for chat session read-only operations.

    This interface is designed for UseCases that only need to query session data
    without modifying it, following CQRS and ISP principles.
    """

    async def get_session_by_id(self, session_id: SessionId) -> ChatSession | None:
        """Get chat session by ID for internal/admin/maintenance paths."""
        ...  # pragma: no cover

    async def get_session_by_id_for_user(self, user_id: UserId, session_id: SessionId) -> ChatSession | None:
        """Get an owner-scoped chat session by ID."""
        ...  # pragma: no cover

    async def get_session_by_import_source_hash_for_user(
        self, user_id: UserId, import_source_hash: ChatImportSourceHash
    ) -> ChatSession | None:
        """Get an owner-scoped chat session previously imported from the same source, if any."""
        ...  # pragma: no cover
