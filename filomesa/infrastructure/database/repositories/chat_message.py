import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import asc, col, desc, select

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.repositories.chat_message_by_id_query import (
    ChatMessageByIdQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_command import (
    ChatMessageCommandRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_list import (
    ChatMessageListRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_query import (
    ChatMessageQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_message_search_query import (
    ChatMessageSearchQueryRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.repositories.chat_message_convert import convert_message_to_domain_entity
from filomesa.infrastructure.database.repositories.chat_message_delete import ChatMessageDeleteMixin
from filomesa.infrastructure.database.repositories.chat_message_search import ChatMessageSearchMixin


class ChatMessageRepositoryImpl(
    ChatMessageSearchMixin,
    ChatMessageDeleteMixin,
    ChatMessageListRepositoryInterface,
    ChatMessageByIdQueryRepositoryInterface,
    ChatMessageQueryRepositoryInterface,
    ChatMessageSearchQueryRepositoryInterface,
    ChatMessageCommandRepositoryInterface,
):
    """ChatMessage child entity repository implementation."""

    def __init__(self, db_session: AsyncSession):
        """Initialize with database session."""
        self._db = db_session

    async def get_message_by_id(self, message_id: MessageId) -> DomainChatMessage | None:
        """Get a chat message by ID."""
        try:
            message_id_obj = uuid.UUID(str(message_id))
        except ValueError, AttributeError, TypeError:
            return None

        stmt = select(InfraChatMessage).where(InfraChatMessage.id == message_id_obj)
        result = await self._db.execute(stmt)
        infra_message = result.scalar_one_or_none()

        return convert_message_to_domain_entity(infra_message) if infra_message else None

    async def get_message_in_session(self, session_id: SessionId, message_id: MessageId) -> DomainChatMessage | None:
        """Get a chat message by ID scoped to a session."""
        try:
            message_id_obj = uuid.UUID(str(message_id))
        except ValueError, AttributeError, TypeError:
            return None

        stmt = select(InfraChatMessage).where(
            InfraChatMessage.id == message_id_obj,
            InfraChatMessage.session_id == session_id,
        )
        result = await self._db.execute(stmt)
        infra_message = result.scalar_one_or_none()

        return convert_message_to_domain_entity(infra_message) if infra_message else None

    async def list_session_messages(
        self,
        session_id: SessionId,
        offset: int,
        limit: int | None,
        order: str,
    ) -> list[DomainChatMessage]:
        """List messages in a chat session."""
        order_clause = asc(InfraChatMessage.created_at) if order == "asc" else desc(InfraChatMessage.created_at)

        stmt = select(InfraChatMessage).where(InfraChatMessage.session_id == session_id).order_by(order_clause)

        if offset > 0:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        result = await self._db.execute(stmt)
        infra_messages = result.scalars().all()

        return [convert_message_to_domain_entity(message) for message in infra_messages]

    async def list_sibling_message_ids_in_session(
        self,
        session_id: SessionId,
        parent_message_id: MessageId | None,
    ) -> list[MessageId]:
        """List every canonical sibling root for one parent in stable order."""
        parent_predicate = (
            col(InfraChatMessage.parent_chat_message_id).is_(None)
            if parent_message_id is None
            else col(InfraChatMessage.parent_chat_message_id) == parent_message_id
        )
        stmt = (
            select(InfraChatMessage.id)
            .where(InfraChatMessage.session_id == session_id, parent_predicate)
            .order_by(col(InfraChatMessage.created_at), col(InfraChatMessage.id))
        )
        result = await self._db.execute(stmt)
        return list(result.scalars().all())

    def _convert_message_to_domain_entity(self, infra_message: InfraChatMessage) -> DomainChatMessage:
        return convert_message_to_domain_entity(infra_message)

    async def search_session_messages(
        self,
        session_id: SessionId,
        query: list[str],
        role: DomainMessageRole | None = None,
        target: MessageSearchTarget | None = None,
        offset: int = 0,
        limit: int = PaginationSettings.DEFAULT_PAGE_SIZE,
    ) -> list[DomainChatMessage]:
        """Delegated to ChatMessageSearchMixin."""
        return await ChatMessageSearchMixin.search_session_messages(
            self, session_id, query, role, target, offset, limit
        )

    async def count_search_results(
        self,
        session_id: SessionId,
        query: list[str],
        role: DomainMessageRole | None = None,
        target: MessageSearchTarget | None = None,
    ) -> int:
        """Delegated to ChatMessageSearchMixin."""
        return await ChatMessageSearchMixin.count_search_results(self, session_id, query, role, target)

    async def add_session_message(self, session_id: SessionId, message: DomainChatMessage) -> DomainChatMessage:
        """Add a message to a chat session (aggregate root operation)."""
        # Import here to avoid circular dependency
        from filomesa.infrastructure.database.repositories.chat_session import (
            ChatSessionRepositoryImpl,
        )

        # Verify session exists
        session_repo = ChatSessionRepositoryImpl(self._db)
        session = await session_repo.get_session_by_id(session_id)
        if session is None:
            raise ValueError(f"Session with ID {session_id} not found")

        # Ensure message belongs to this session
        if message.session_id != session_id:
            message.session_id = session_id

        # Delegate to internal save method
        return await self._save_message_internal(message)

    async def _save_message_internal(self, message: DomainChatMessage) -> DomainChatMessage:
        """Save a chat message to storage (internal use only - prefer ChatSession aggregate root operations)."""
        from filomesa.infrastructure.database.repositories.chat_message_save_helper import (
            save_message_internal,
        )

        return await save_message_internal(self._db, message)
