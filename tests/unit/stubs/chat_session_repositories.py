"""Stub implementations for chat session repository interfaces."""

from datetime import datetime

from filomesa.domain.repositories.chat_session_command import ChatSessionCommandRepositoryInterface
from filomesa.domain.repositories.chat_session_list_query import ChatSessionListQueryRepositoryInterface
from filomesa.domain.repositories.chat_session_query import ChatSessionQueryRepositoryInterface
from filomesa.domain.repositories.chat_session_retention_query import ChatSessionRetentionQueryRepositoryInterface
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionSort
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    ChatImportSourceHash,
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
    WireModelId,
)

from .durable_action_repository import StubDurableActionRepository
from .helpers import CallTracker


class StubChatSessionQueryRepository(
    ChatSessionQueryRepositoryInterface,
    ChatSessionListQueryRepositoryInterface,
    ChatSessionRetentionQueryRepositoryInterface,
):
    """Stub implementation of ChatSessionQueryRepositoryInterface for testing."""

    def __init__(self) -> None:
        """Initialize with empty session storage."""
        self._sessions: dict[SessionId, ChatSession] = {}

        # Call tracking
        self.get_session_by_id_calls = CallTracker()
        self.get_session_by_id_for_user_calls = CallTracker()
        self.list_user_sessions_calls = CallTracker()
        self.list_sessions_older_than_calls = CallTracker()

    def add_session(self, session: ChatSession) -> None:
        """Add a chat session to the stub storage."""
        self._sessions[session.id] = session

    async def get_session_by_id(self, session_id: SessionId) -> ChatSession | None:
        """Get session by ID."""
        self.get_session_by_id_calls.record(session_id)
        return self._sessions.get(session_id)

    async def get_session_by_id_for_user(self, user_id: UserId, session_id: SessionId) -> ChatSession | None:
        """Get session by ID scoped to a user."""
        self.get_session_by_id_for_user_calls.record(user_id, session_id)
        session = self._sessions.get(session_id)
        if session is None or session.user_id != user_id:
            return None
        return session

    async def get_session_by_import_source_hash_for_user(
        self, user_id: UserId, import_source_hash: ChatImportSourceHash
    ) -> ChatSession | None:
        """Get an owner-scoped session previously imported from the same source, if any."""
        for session in self._sessions.values():
            if session.user_id == user_id and session.import_source_hash == import_source_hash:
                return session
        return None

    async def list_user_sessions(
        self,
        user_id: UserId,
        offset: int,
        limit: int,
        title_query: str | None = None,
        model_id: WireModelId | None = None,
        sort: ChatSessionSort = ChatSessionSort.LAST_ACTIVITY_DESC,
    ) -> list[ChatSession]:
        """List chat sessions for a specific user."""
        self.list_user_sessions_calls.record(user_id, offset, limit, title_query, model_id, sort)
        sessions = [s for s in self._sessions.values() if s.user_id == user_id]
        if title_query:
            sessions = [s for s in sessions if title_query.casefold() in (s.title or "").casefold()]
        if sort == ChatSessionSort.TITLE_ASC:
            sessions.sort(key=lambda s: ((s.title or "").casefold(), -s.last_activity.timestamp(), str(s.id)))
        elif sort == ChatSessionSort.TITLE_DESC:
            sessions.sort(
                key=lambda s: ((s.title or "").casefold(), s.last_activity.timestamp(), str(s.id)), reverse=True
            )
        else:
            sessions.sort(key=lambda s: s.last_activity, reverse=sort == ChatSessionSort.LAST_ACTIVITY_DESC)
        return sessions[offset : offset + limit]

    async def count_user_sessions(
        self,
        user_id: UserId,
        title_query: str | None = None,
        model_id: WireModelId | None = None,
    ) -> int:
        """Count filtered sessions for list use-case tests."""
        sessions = [s for s in self._sessions.values() if s.user_id == user_id]
        if title_query:
            sessions = [s for s in sessions if title_query.casefold() in (s.title or "").casefold()]
        return len(sessions)

    async def list_sessions_older_than(self, older_than: datetime, limit: int) -> list[ChatSession]:
        """List sessions older than the cutoff."""
        self.list_sessions_older_than_calls.record(older_than, limit)
        sessions = [s for s in self._sessions.values() if s.last_activity < older_than]
        sessions.sort(key=lambda s: s.last_activity)
        return sessions[:limit]


class StubChatSessionCommandRepository(ChatSessionCommandRepositoryInterface):
    """Stub implementation of ChatSessionCommandRepositoryInterface for testing."""

    def __init__(
        self,
        query_repo: StubChatSessionQueryRepository,
        settlement_repo: StubDurableActionRepository | None = None,
        initialize_settlement: bool = False,
    ) -> None:
        """Initialize with reference to query repository for shared storage."""
        self._sessions = query_repo._sessions
        self._settlement_repo = settlement_repo
        self._initialize_settlement = initialize_settlement

        # Call tracking
        self.create_session_calls = CallTracker()
        self.update_session_calls = CallTracker()
        self.update_session_for_user_calls = CallTracker()
        self.delete_session_calls = CallTracker()
        self.delete_session_for_user_calls = CallTracker()
        self.bump_session_revision_for_user_calls = CallTracker()
        self.bump_session_revision_for_durable_action_calls = CallTracker()
        self.initialize_session_runtime_selection_calls = CallTracker()
        self.settle_session_runtime_leaf_calls = CallTracker()

    async def create_session(self, session: ChatSession) -> ChatSession:
        """Create a new session."""
        self.create_session_calls.record(session)
        self._sessions[session.id] = session
        if self._settlement_repo is not None and self._initialize_settlement:
            self._settlement_repo.settlements[session.id] = SessionSettlementRecord(
                session_id=session.id,
                status=RuntimeHistoryStatus.SETTLED,
                settled_revision=session.revision,
                settlement_generation=1,
                selection_kind=RuntimeSelectionKind.EMPTY,
                selected_message_id=None,
                settled_action_id=None,
                updated_at=self._settlement_repo.db_now,
            )
        return session

    async def update_session(self, session: ChatSession) -> ChatSession:
        """Update an existing session."""
        self.update_session_calls.record(session)
        self._sessions[session.id] = session
        return session

    async def update_session_for_user(
        self,
        session: ChatSession,
        user_id: UserId,
        expected_revision: SessionRevision,
    ) -> ChatSession | None:
        """Update a session when owner and revision match."""
        self.update_session_for_user_calls.record(session, user_id, expected_revision)
        current = self._sessions.get(session.id)
        if current is None or current.user_id != user_id or current.revision != expected_revision:
            return None
        updated = session.model_copy(update={"revision": expected_revision + 1})
        self._sessions[session.id] = updated
        return updated

    async def delete_session(self, session_id: SessionId) -> bool:
        """Delete a session."""
        self.delete_session_calls.record(session_id)
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False

    async def delete_session_for_user(
        self, user_id: UserId, session_id: SessionId, expected_revision: SessionRevision
    ) -> bool:
        """Delete a session when owner and revision match."""
        self.delete_session_for_user_calls.record(user_id, session_id, expected_revision)
        current = self._sessions.get(session_id)
        if current is None or current.user_id != user_id or current.revision != expected_revision:
            return False
        del self._sessions[session_id]
        return True

    async def bump_session_revision_for_user(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
    ) -> ChatSession | None:
        """Bump a session revision when owner and revision match."""
        self.bump_session_revision_for_user_calls.record(user_id, session_id, expected_revision)
        current = self._sessions.get(session_id)
        if current is None or current.user_id != user_id or current.revision != expected_revision:
            return None
        updated = current.model_copy(update={"revision": expected_revision + 1})
        self._sessions[session_id] = updated
        return updated

    async def bump_session_revision_for_durable_action(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
        action_id: ActionId,
    ) -> ChatSession | None:
        """Bump a session revision for a durable action in stub storage."""
        self.bump_session_revision_for_durable_action_calls.record(
            user_id,
            session_id,
            expected_revision,
            action_id,
        )
        return await self.bump_session_revision_for_user(user_id, session_id, expected_revision)

    async def initialize_session_runtime_selection(
        self,
        session_id: SessionId,
        selected_message_id: MessageId,
    ) -> None:
        """Record initial runtime selection updates in stub storage."""
        self.initialize_session_runtime_selection_calls.record(session_id, selected_message_id)

    async def settle_session_runtime_leaf(
        self,
        session_id: SessionId,
        expected_revision: SessionRevision,
        next_revision: SessionRevision,
        selected_message_id: MessageId,
    ) -> None:
        """Record runtime leaf settlement updates in stub storage."""
        self.settle_session_runtime_leaf_calls.record(
            session_id,
            expected_revision,
            next_revision,
            selected_message_id,
        )
