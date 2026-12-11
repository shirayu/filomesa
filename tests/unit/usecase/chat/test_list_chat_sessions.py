"""Tests for ListChatSessionsUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.usecase.chat.list_chat_sessions import (
    ListChatSessionsUseCase,
    ListChatSessionsUseCaseRequest,
    ListChatSessionsUseCaseResponse,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestListChatSessionsUseCase:
    """Test cases for ListChatSessionsUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create a unit of work for session listing."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> ListChatSessionsUseCase:
        """Create ListChatSessionsUseCase instance."""
        return ListChatSessionsUseCase(uow)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.uuid4()

    @pytest.fixture
    def sample_sessions(self, user_id: uuid.UUID) -> list[ChatSession]:
        """Sample chat sessions."""
        return [
            ChatSession(
                id=uuid.uuid4(),
                user_id=user_id,
                title="Session 1",
                created_at=datetime.now(UTC),
                last_activity=datetime.now(UTC),
            ),
            ChatSession(
                id=uuid.uuid4(),
                user_id=user_id,
                title="Session 2",
                created_at=datetime.now(UTC),
                last_activity=datetime.now(UTC),
            ),
        ]

    @pytest.mark.asyncio
    async def test_list_chat_sessions_success(
        self,
        use_case: ListChatSessionsUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_sessions: list[ChatSession],
    ) -> None:
        """Test successful chat sessions listing."""
        # Setup - add sessions to stub repository
        for session in sample_sessions:
            uow.chat_session_list_query._sessions[session.id] = session

        request = ListChatSessionsUseCaseRequest(user_id=user_id, page=0, limit=50)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, ListChatSessionsUseCaseResponse)
        assert len(result.sessions) == 2
        assert result.page == 0
        assert result.limit == 50
        assert result.has_more is False
        assert result.next_page is None
        # Sessions are sorted by last_activity (descending)
        session_titles = {s.title for s in result.sessions}
        assert session_titles == {"Session 1", "Session 2"}

    @pytest.mark.asyncio
    async def test_list_chat_sessions_with_pagination(
        self,
        use_case: ListChatSessionsUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        sample_sessions: list[ChatSession],
    ) -> None:
        """Test chat sessions listing with pagination."""
        # Setup - add sessions to stub repository
        for session in sample_sessions:
            uow.chat_session_list_query._sessions[session.id] = session

        request = ListChatSessionsUseCaseRequest(user_id=user_id, page=0, limit=1)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert result.page == 0
        assert result.limit == 1
        assert len(result.sessions) == 1
        assert result.has_more is True
        assert result.next_page == 1

    @pytest.mark.asyncio
    async def test_list_chat_sessions_empty_result(self, use_case: ListChatSessionsUseCase, user_id: uuid.UUID) -> None:
        """Test chat sessions listing with no sessions."""
        # Setup - no sessions in repository
        request = ListChatSessionsUseCaseRequest(user_id=user_id, page=0, limit=50)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.sessions) == 0
        assert result.page == 0
        assert result.limit == 50
        assert result.has_more is False
        assert result.next_page is None
