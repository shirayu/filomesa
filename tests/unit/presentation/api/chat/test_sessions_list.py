"""Tests for list chat sessions endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.presentation.api.chat_sessions_list import list_chat_sessions
from filomesa.usecase.chat.list_chat_sessions import ListChatSessionsUseCase, ListChatSessionsUseCaseResponse


class TestListChatSessionsEndpoint:
    """Tests for list_chat_sessions endpoint."""

    @pytest.fixture
    def mock_list_chat_sessions_usecase(self) -> AsyncMock:
        """Mock ListChatSessionsUseCase."""
        return AsyncMock(spec=ListChatSessionsUseCase)

    @pytest.fixture
    def sample_sessions(self, sample_user: User) -> list[ChatSession]:
        """Sample chat sessions for listing."""
        now = datetime.now(UTC)
        assert sample_user.id is not None
        return [
            ChatSession(
                id=uuid.uuid4(),
                user_id=sample_user.id,
                title="Session 1",
                created_at=now,
                last_activity=now,
            ),
            ChatSession(
                id=uuid.uuid4(),
                user_id=sample_user.id,
                title="Session 2",
                created_at=now,
                last_activity=now,
            ),
        ]

    @pytest.mark.asyncio
    async def test_list_chat_sessions_returns_paginated_response(
        self,
        mock_list_chat_sessions_usecase: AsyncMock,
        sample_user: User,
        sample_sessions: list[ChatSession],
    ) -> None:
        """Ensure response mirrors use case data and pagination."""
        mock_list_chat_sessions_usecase.execute.return_value = ListChatSessionsUseCaseResponse(
            sessions=sample_sessions,
            page=2,
            limit=10,
            has_more=True,
            next_page=3,
            total_count=21,
        )

        response = await list_chat_sessions(
            page=2,
            limit=10,
            current_user=sample_user,
            usecase=mock_list_chat_sessions_usecase,
        )

        assert response.page == 2
        assert response.limit == 10
        assert len(response.sessions) == len(sample_sessions)
        assert response.sessions[0].id == sample_sessions[0].id
        assert response.has_more is True
        assert response.next_page == 3
        assert response.total_count == 21
        mock_list_chat_sessions_usecase.execute.assert_awaited_once()
        usecase_request = mock_list_chat_sessions_usecase.execute.await_args[0][0]
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.page == 2
        assert usecase_request.limit == 10
