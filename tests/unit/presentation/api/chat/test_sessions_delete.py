"""Tests for delete chat session endpoint."""

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.presentation.api.chat_sessions_detail import delete_chat_session
from filomesa.usecase.chat.delete_chat_session import DeleteChatSessionUseCase, DeleteChatSessionUseCaseResponse
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence


class TestDeleteChatSessionEndpoint:
    """Tests for delete_chat_session endpoint."""

    @pytest.fixture
    def mock_delete_chat_session_usecase(self) -> AsyncMock:
        """Mock DeleteChatSessionUseCase."""
        return AsyncMock(spec=DeleteChatSessionUseCase)

    @pytest.mark.asyncio
    async def test_delete_chat_session_returns_success(
        self, mock_delete_chat_session_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Ensure delete result is returned."""
        session_id = uuid.uuid4()
        mock_delete_chat_session_usecase.execute.return_value = DeleteChatSessionUseCaseResponse(
            success=True,
            evidence=make_persisted_mutation_evidence(
                session_id=session_id,
                session_revision=1,
                mutation_id=PersistedMutationId.DELETE_SESSION,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_DELETE_API,
            ),
        )

        response = await delete_chat_session(
            session_id,
            1,
            sample_user,
            mock_delete_chat_session_usecase,
        )

        assert response.success is True
        mock_delete_chat_session_usecase.execute.assert_awaited_once()
        usecase_request = mock_delete_chat_session_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == session_id
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.expected_revision == 1
