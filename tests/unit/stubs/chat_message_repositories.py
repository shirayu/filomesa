"""Stub implementations for chat message repository interfaces."""

import uuid
from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.chat_message_command import (
    ChatMessageCommandRepositoryInterface,
    DeletedMessageGraph,
)
from filomesa.domain.repositories.chat_message_query import ChatMessageQueryRepositoryInterface
from filomesa.domain.repositories.chat_message_search_query import ChatMessageSearchQueryRepositoryInterface
from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.durable_settlement_contract import SettledGraphSelection
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget

from .durable_action_repository import StubDurableActionRepository
from .helpers import CallTracker


class StubChatMessageQueryRepository(ChatMessageQueryRepositoryInterface, ChatMessageSearchQueryRepositoryInterface):
    """Stub implementation of ChatMessageQueryRepositoryInterface for testing."""

    def __init__(self) -> None:
        """Initialize with empty message storage."""
        self._messages: dict[uuid.UUID, ChatMessage] = {}

        # Call tracking
        self.list_session_messages_calls = CallTracker()
        self.count_session_messages_calls = CallTracker()
        self.get_message_by_id_calls = CallTracker()
        self.get_message_in_session_calls = CallTracker()
        self.get_descendant_message_ids_calls = CallTracker()
        self.list_sibling_message_ids_in_session_calls = CallTracker()
        self.search_session_messages_calls = CallTracker()
        self.count_search_results_calls = CallTracker()

    async def list_session_messages(
        self,
        session_id: SessionId,
        offset: int,
        limit: int | None,
        order: str,  # "asc" or "desc"
    ) -> list[ChatMessage]:
        """List messages in a chat session."""
        self.list_session_messages_calls.record(session_id, offset, limit, order)
        messages = [m for m in self._messages.values() if m.session_id == session_id]

        # Sort by created_at (use epoch 0 for None values)
        reverse = order == "desc"
        messages.sort(key=lambda m: m.created_at or datetime.fromtimestamp(0, UTC), reverse=reverse)

        if limit is not None:
            return messages[offset : offset + limit]
        return messages[offset:]

    async def get_message_by_id(self, message_id: MessageId) -> ChatMessage | None:
        """Get a chat message by ID."""
        self.get_message_by_id_calls.record(message_id)
        return self._messages.get(message_id)

    async def get_message_in_session(self, session_id: SessionId, message_id: MessageId) -> ChatMessage | None:
        """Get a chat message by ID scoped to a session."""
        self.get_message_in_session_calls.record(session_id, message_id)
        message = self._messages.get(message_id)
        if message is None or message.session_id != session_id:
            return None
        return message

    async def get_descendant_message_ids(self, session_id: SessionId, message_id: MessageId) -> list[MessageId]:
        """Get all descendant message IDs within the session scope."""
        self.get_descendant_message_ids_calls.record(session_id, message_id)
        descendants: list[MessageId] = []

        def collect_descendants(parent_id: MessageId) -> None:
            for msg in self._messages.values():
                if msg.session_id == session_id and msg.parent_chat_message_id == parent_id and msg.id is not None:
                    descendants.append(msg.id)
                    collect_descendants(msg.id)

        collect_descendants(message_id)
        return descendants

    async def list_sibling_message_ids_in_session(
        self,
        session_id: SessionId,
        parent_message_id: MessageId | None,
    ) -> list[MessageId]:
        """List sibling roots from canonical in-memory state."""
        self.list_sibling_message_ids_in_session_calls.record(session_id, parent_message_id)
        return [
            message.id
            for message in self._messages.values()
            if message.id is not None
            and message.session_id == session_id
            and message.parent_chat_message_id == parent_message_id
        ]

    async def search_session_messages(
        self,
        session_id: SessionId,
        query: list[str],
        role: MessageRole | None = None,
        target: MessageSearchTarget | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ChatMessage]:
        """Search messages in a chat session by content."""
        self.search_session_messages_calls.record(session_id, query, role, target, offset, limit)
        terms = [term.strip().lower() for term in query if term.strip()]
        if target == MessageSearchTarget.TITLE:
            return []
        messages = [
            m
            for m in self._messages.values()
            if m.session_id == session_id
            and self._content_contains_terms(m.text_content, terms)
            and (role is None or m.role == role)
        ]
        messages.sort(key=lambda m: m.created_at or datetime.fromtimestamp(0, UTC), reverse=True)
        return messages[offset : offset + limit]

    async def count_search_results(
        self,
        session_id: SessionId,
        query: list[str],
        role: MessageRole | None = None,
        target: MessageSearchTarget | None = None,
    ) -> int:
        """Count matching messages in a chat session."""
        self.count_search_results_calls.record(session_id, query, role, target)
        terms = [term.strip().lower() for term in query if term.strip()]
        if target == MessageSearchTarget.TITLE:
            return 0
        return sum(
            1
            for m in self._messages.values()
            if m.session_id == session_id
            and self._content_contains_terms(m.text_content, terms)
            and (role is None or m.role == role)
        )

    async def search_user_messages(
        self,
        user_id: UserId,
        query: list[str],
        role: MessageRole | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CrossSessionChatMessageSearchResult]:
        """Search all messages belonging to sessions owned by the supplied user in tests."""
        terms = [term.strip().lower() for term in query if term.strip()]
        messages = [
            message
            for message in self._messages.values()
            if message.user_id == user_id
            and self._content_contains_terms(message.text_content, terms)
            and (role is None or message.role == role)
        ]
        messages.sort(
            key=lambda message: (message.created_at or datetime.fromtimestamp(0, UTC), str(message.id)),
            reverse=True,
        )
        return [
            CrossSessionChatMessageSearchResult(message=message, session_title=None)
            for message in messages[offset : offset + limit]
        ]

    async def count_user_search_results(
        self,
        user_id: UserId,
        query: list[str],
        role: MessageRole | None = None,
    ) -> int:
        """Count all matching messages belonging to a user in tests."""
        terms = [term.strip().lower() for term in query if term.strip()]
        return sum(
            1
            for message in self._messages.values()
            if message.user_id == user_id
            and self._content_contains_terms(message.text_content, terms)
            and (role is None or message.role == role)
        )

    def _split_terms(self, query: str) -> list[str]:
        normalized_query = query.strip().lower()
        terms = [term for term in normalized_query.split() if term]
        return terms or ([normalized_query] if normalized_query else [])

    def _content_contains_terms(self, content: str, terms: list[str]) -> bool:
        lowered_content = content.lower()
        return all(term in lowered_content for term in terms)


class StubChatMessageCommandRepository(ChatMessageCommandRepositoryInterface):
    """Stub implementation of ChatMessageCommandRepositoryInterface for testing."""

    def __init__(
        self,
        query_repo: StubChatMessageQueryRepository,
        settlement_repo: StubDurableActionRepository | None = None,
    ) -> None:
        """Initialize with reference to query repository for shared storage."""
        self._messages = query_repo._messages
        self._settlement_repo = settlement_repo

        # Call tracking
        self.add_session_message_calls = CallTracker()
        self.remove_session_message_calls = CallTracker()
        self.remove_session_messages_calls = CallTracker()
        self.remove_settled_session_message_graph_calls = CallTracker()

    async def add_session_message(self, session_id: SessionId, message: ChatMessage) -> ChatMessage:
        """Add a message to a chat session."""
        self.add_session_message_calls.record(session_id, message)
        if message.id is not None:
            self._messages[message.id] = message
            if self._settlement_repo is not None:
                settlement = self._settlement_repo.settlements.get(session_id)
                if settlement is not None and settlement.status == RuntimeHistoryStatus.SETTLED:
                    self._settlement_repo.settlements[session_id] = settlement.model_copy(
                        update={
                            "settlement_generation": settlement.settlement_generation + 1,
                            "selection_kind": RuntimeSelectionKind.SELECTED_LEAF,
                            "selected_message_id": message.id,
                            "updated_at": self._settlement_repo.db_now,
                        }
                    )
        return message

    async def remove_session_message(self, session_id: SessionId, message_id: MessageId) -> bool:
        """Remove a message from a chat session."""
        self.remove_session_message_calls.record(session_id, message_id)
        if message_id in self._messages:
            del self._messages[message_id]
            return True
        return False

    async def remove_session_messages(
        self,
        session_id: SessionId,
        message_ids: tuple[MessageId, ...],
    ) -> DeletedMessageGraph:
        """Remove multiple messages and their descendants from a chat session."""
        self.remove_session_messages_calls.record(session_id, message_ids)

        def collect_descendants(parent_id: MessageId) -> list[MessageId]:
            descendants: list[MessageId] = []
            for msg in self._messages.values():
                if msg.parent_chat_message_id == parent_id and msg.id is not None:
                    descendants.append(msg.id)
                    descendants.extend(collect_descendants(msg.id))
            return descendants

        to_delete: set[MessageId] = set()
        for message_id in message_ids:
            to_delete.add(message_id)
            to_delete.update(collect_descendants(message_id))

        descendants = to_delete - set(message_ids)
        for delete_id in to_delete:
            if delete_id in self._messages:
                del self._messages[delete_id]
        return DeletedMessageGraph(
            root_message_ids=message_ids,
            descendant_message_ids=tuple(descendants),
        )

    async def remove_settled_session_message_graph(
        self,
        session_id: SessionId,
        message_ids: tuple[MessageId, ...],
        expected_revision: SessionRevision,
        next_revision: SessionRevision,
        selection: SettledGraphSelection,
    ) -> DeletedMessageGraph:
        """Stage the post-selection before deleting messages in stub storage."""
        self.remove_settled_session_message_graph_calls.record(
            session_id,
            message_ids,
            expected_revision,
            next_revision,
            selection,
        )
        settlement_repo = self._settlement_repo
        settlement = settlement_repo.settlements.get(session_id) if settlement_repo else None
        if (
            settlement is None
            or settlement.status != RuntimeHistoryStatus.SETTLED
            or settlement.settled_revision != expected_revision
        ):
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Settled graph mutation synchronization failed")
        if settlement_repo is None:  # pragma: no cover - narrowed by the settlement check above
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Session settlement repository is missing")
        settlement_repo.settlements[session_id] = settlement.model_copy(
            update={
                "settled_revision": next_revision,
                "settlement_generation": settlement.settlement_generation + 1,
                "selection_kind": selection.kind,
                "selected_message_id": selection.message_id,
                "updated_at": settlement_repo.db_now,
            }
        )
        return await self.remove_session_messages(session_id, message_ids)
