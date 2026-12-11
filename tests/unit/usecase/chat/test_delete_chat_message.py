"""Tests for DeleteChatMessageUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.delete_chat_message import (
    DeleteChatMessageUseCase,
    DeleteChatMessageUseCaseRequest,
    DeleteChatMessageUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationStepKind,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestDeleteChatMessageUseCase:
    """Test cases for DeleteChatMessageUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork(initialize_session_settlements=True)

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> DeleteChatMessageUseCase:
        """Create DeleteChatMessageUseCase instance."""
        from unittest.mock import AsyncMock

        from filomesa.domain.services.media_storage import MediaStorageInterface

        mock_storage = AsyncMock(spec=MediaStorageInterface)
        return DeleteChatMessageUseCase(uow=uow, storage=mock_storage)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.uuid4()

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        """Sample session ID."""
        return uuid.uuid4()

    @pytest.fixture
    def message_id(self) -> uuid.UUID:
        """Sample message ID."""
        return uuid.uuid4()

    @pytest.fixture
    def sample_message(self, message_id: uuid.UUID, session_id: uuid.UUID, user_id: uuid.UUID) -> ChatMessage:
        """Sample chat message."""
        msg = make_text_message(
            MessageRole.USER, "Test message", message_id=message_id, session_id=session_id, user_id=user_id
        )
        msg.created_at = datetime.now(UTC)
        return msg

    @pytest.mark.asyncio
    async def test_delete_chat_message_success(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
        sample_message: ChatMessage,
    ) -> None:
        """Test successful chat message deletion."""
        # Setup - add session and messages to stub repository
        await uow.chat_session_command.create_session(sample_session)
        await uow.chat_message_command.add_session_message(session_id, sample_message)
        # Add descendant messages
        d1_id = uuid.uuid4()
        descendant1 = make_text_message(
            MessageRole.ASSISTANT, "Descendant 1", message_id=d1_id, session_id=session_id, user_id=user_id
        )
        descendant1.parent_chat_message_id = message_id
        descendant1.created_at = datetime.now(UTC)
        d2_id = uuid.uuid4()
        descendant2 = make_text_message(
            MessageRole.USER, "Descendant 2", message_id=d2_id, session_id=session_id, user_id=user_id
        )
        descendant2.parent_chat_message_id = message_id
        descendant2.created_at = datetime.now(UTC)
        await uow.chat_message_command.add_session_message(session_id, descendant1)
        await uow.chat_message_command.add_session_message(session_id, descendant2)

        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=user_id, expected_revision=1
        )

        # Execute
        result: DeleteChatMessageUseCaseResponse = await use_case.execute(request)

        # Verify
        assert isinstance(result, DeleteChatMessageUseCaseResponse)
        assert result.deleted_message_id == message_id
        assert result.deleted_descendant_count == 2
        assert result.evidence.mutation_id == PersistedMutationId.DELETE_MESSAGE
        assert result.evidence.caller_kind == PersistedMutationCallerKind.CHAT_MESSAGE_DELETE_API
        assert result.evidence.persisted_step_kind == PersistedMutationStepKind.MESSAGE_DELETE
        assert result.evidence.session_revision == 2
        assert uow._committed is True
        assert uow.media_asset_cleanup.marked_unreferenced_keys == [()]

    @pytest.mark.asyncio
    async def test_delete_chat_message_classifies_lost_revision_bump_as_conflict(
        self,
        monkeypatch: pytest.MonkeyPatch,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
        sample_message: ChatMessage,
    ) -> None:
        """A delete whose revision bump loses reports conflict and does not commit."""
        await uow.chat_session_command.create_session(sample_session)
        await uow.chat_message_command.add_session_message(session_id, sample_message)

        async def lose_bump_after_concurrent_update(*args: object, **kwargs: object) -> None:
            await uow.chat_session_command.update_session(sample_session.model_copy(update={"revision": 2}))
            return None

        monkeypatch.setattr(
            uow.chat_session_command, "bump_session_revision_for_user", lose_bump_after_concurrent_update
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                DeleteChatMessageUseCaseRequest(
                    session_id=session_id,
                    message_id=message_id,
                    user_id=user_id,
                    expected_revision=1,
                )
            )

        assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
        uow.assert_not_committed()
        uow.assert_rolled_back()

    @pytest.mark.asyncio
    async def test_delete_chat_message_session_not_found(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
    ) -> None:
        """Test chat message deletion when session not found."""
        # Setup - no session in repository
        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=user_id, expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception: AppException = exc_info.value
        assert exception.error_code == ChatErrorCode.SESSION_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_message_other_user_session_not_found(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat message deletion when user doesn't have access."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        other_user_id = uuid.uuid4()
        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=other_user_id, expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception: AppException = exc_info.value
        assert exception.error_code == ChatErrorCode.SESSION_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_message_not_found(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat message deletion when message not found."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=user_id, expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception: AppException = exc_info.value
        assert exception.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_message_wrong_session(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
        sample_message: ChatMessage,
    ) -> None:
        """Test chat message deletion when message belongs to different session."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)
        # Message belongs to different session
        different_session_id = uuid.uuid4()
        sample_message.session_id = different_session_id
        await uow.chat_message_command.add_session_message(different_session_id, sample_message)

        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=user_id, expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exception: AppException = exc_info.value
        assert exception.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_message_deletion_failed(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
        sample_message: ChatMessage,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Simulate a deletion failure to ensure MESSAGE_DELETE_FAILED is raised."""
        await uow.chat_session_command.create_session(sample_session)
        await uow.chat_message_command.add_session_message(session_id, sample_message)

        async def failing_remove_settled_graph(*args: object, **kwargs: object) -> None:
            raise AppException(ChatErrorCode.MESSAGE_DELETE_FAILED)

        monkeypatch.setattr(
            uow.chat_message_command,
            "remove_settled_session_message_graph",
            failing_remove_settled_graph,
        )

        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=user_id, expected_revision=1
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.MESSAGE_DELETE_FAILED
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_chat_message_no_descendants(
        self,
        use_case: DeleteChatMessageUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        sample_session: ChatSession,
        sample_message: ChatMessage,
    ) -> None:
        """Test successful deletion of message with no descendants."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)
        await uow.chat_message_command.add_session_message(session_id, sample_message)

        request = DeleteChatMessageUseCaseRequest(
            session_id=session_id, message_id=message_id, user_id=user_id, expected_revision=1
        )

        # Execute
        result: DeleteChatMessageUseCaseResponse = await use_case.execute(request)

        # Verify
        assert isinstance(result, DeleteChatMessageUseCaseResponse)
        assert result.deleted_message_id == message_id
        assert result.deleted_descendant_count == 0
        assert uow._committed is True
