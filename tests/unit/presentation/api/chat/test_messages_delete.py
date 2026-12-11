"""Tests for delete chat message endpoint."""

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.presentation.api.chat_message_delete import delete_chat_message
from filomesa.usecase.chat.delete_chat_message import (
    DeleteChatMessageUseCase,
    DeleteChatMessageUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence


class TestDeleteChatMessageEndpoint:
    """Tests for delete_chat_message endpoint."""

    @pytest.fixture
    def mock_delete_chat_message_usecase(self) -> AsyncMock:
        """Mock DeleteChatMessageUseCase."""
        return AsyncMock(spec=DeleteChatMessageUseCase)

    @pytest.mark.asyncio
    async def test_delete_chat_message_returns_success(
        self, mock_delete_chat_message_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Ensure delete result is returned with correct message and descendant count."""
        session_id = uuid.uuid4()
        message_id = uuid.uuid4()
        mock_delete_chat_message_usecase.execute.return_value = DeleteChatMessageUseCaseResponse(
            deleted_message_id=message_id,
            deleted_descendant_count=3,
            session_revision=2,
            evidence=make_persisted_mutation_evidence(
                session_id=session_id,
                session_revision=2,
                mutation_id=PersistedMutationId.DELETE_MESSAGE,
                caller_kind=PersistedMutationCallerKind.CHAT_MESSAGE_DELETE_API,
            ),
        )

        response = await delete_chat_message(
            session_id,
            message_id,
            1,
            sample_user,
            mock_delete_chat_message_usecase,
        )

        assert response.deleted_message_id == message_id
        assert response.deleted_descendant_count == 3
        assert response.session_revision == 2
        mock_delete_chat_message_usecase.execute.assert_awaited_once()
        usecase_request = mock_delete_chat_message_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == session_id
        assert usecase_request.message_id == message_id
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.expected_revision == 1
