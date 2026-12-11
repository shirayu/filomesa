"""Tests for the canonical branch delete API."""

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.presentation.api.chat_message_delete import delete_chat_branch
from filomesa.presentation.schemas.requests.chat import DeleteChatBranchRequest
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence


class TestDeleteChatBranchEndpoint:
    """Tests for the singular-target branch delete endpoint."""

    @pytest.fixture
    def mock_delete_chat_messages_usecase(self) -> AsyncMock:
        """Mock DeleteChatMessagesUseCase."""
        return AsyncMock(spec=DeleteChatMessagesUseCase)

    @pytest.mark.asyncio
    async def test_delete_chat_messages_returns_success(
        self, mock_delete_chat_messages_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Ensure canonical branch result is returned with correct ids, count, and revision."""
        session_id = uuid.uuid4()
        message_id_a = uuid.uuid4()
        message_id_b = uuid.uuid4()
        mock_delete_chat_messages_usecase.execute.return_value = DeleteChatMessagesUseCaseResponse(
            deleted_message_ids=[message_id_a, message_id_b],
            deleted_descendant_count=1,
            session_revision=2,
            evidence=make_persisted_mutation_evidence(
                session_id=session_id,
                session_revision=2,
                mutation_id=PersistedMutationId.BRANCH_DELETE,
                caller_kind=PersistedMutationCallerKind.CHAT_BRANCH_DELETE_API,
            ),
        )

        request = DeleteChatBranchRequest(expected_revision=1, target_message_id=message_id_a)

        response = await delete_chat_branch(
            session_id,
            request,
            sample_user,
            mock_delete_chat_messages_usecase,
        )

        assert response.deleted_message_ids == [message_id_a, message_id_b]
        assert response.deleted_descendant_count == 1
        assert response.session_revision == 2
        mock_delete_chat_messages_usecase.execute.assert_awaited_once()
        usecase_request = mock_delete_chat_messages_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == session_id
        assert usecase_request.target_message_id == message_id_a
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.expected_revision == 1
