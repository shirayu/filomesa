"""Tests for DeleteChatSessionUseCase."""

import uuid

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.usecase.chat.delete_chat_session import (
    DeleteChatSessionUseCase,
    DeleteChatSessionUseCaseRequest,
    DeleteChatSessionUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestDeleteChatSessionUseCase:
    """Test cases for DeleteChatSessionUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> DeleteChatSessionUseCase:
        """Create DeleteChatSessionUseCase instance."""
        from unittest.mock import AsyncMock

        from filomesa.domain.services.media_storage import MediaStorageInterface

        mock_storage = AsyncMock(spec=MediaStorageInterface)
        return DeleteChatSessionUseCase(uow=uow, storage=mock_storage)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.uuid4()

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        """Sample session ID."""
        return uuid.uuid4()

    @pytest.mark.asyncio
    async def test_delete_chat_session_success(
        self,
        use_case: DeleteChatSessionUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test successful chat session deletion."""
        # Setup - add session to stub repository
        await uow.chat_session_command.create_session(sample_session)

        request = DeleteChatSessionUseCaseRequest(session_id=session_id, user_id=user_id, expected_revision=1)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, DeleteChatSessionUseCaseResponse)
        assert result.success is True
        assert result.evidence.mutation_id == PersistedMutationId.DELETE_SESSION
        assert result.evidence.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_DELETE_API
        assert result.evidence.persisted_step_kind == PersistedMutationStepKind.SESSION_DELETE
        assert result.evidence.source == PersistedMutationRevisionBatonSource.NONE
        assert uow._committed is True
        assert uow.media_asset_cleanup.marked_unreferenced_keys == [()]

        # Verify session was deleted
        deleted_session = await uow.chat_session_query.get_session_by_id(session_id)
        assert deleted_session is None

    @pytest.mark.asyncio
    async def test_delete_chat_session_preserves_maintenance_actual_mutation_caller(
        self,
        use_case: DeleteChatSessionUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        await uow.chat_session_command.create_session(sample_session)

        result = await use_case.execute(
            DeleteChatSessionUseCaseRequest(
                session_id=session_id,
                user_id=user_id,
                expected_revision=1,
                caller_kind=PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS,
            )
        )

        assert result.evidence.mutation_id == PersistedMutationId.DELETE_SESSION
        assert result.evidence.caller_kind == PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS

    @pytest.mark.asyncio
    async def test_delete_chat_session_not_found(
        self, use_case: DeleteChatSessionUseCase, user_id: uuid.UUID, session_id: uuid.UUID
    ) -> None:
        """Test chat session deletion when session not found."""
        # Setup - no session in repository
        request = DeleteChatSessionUseCaseRequest(session_id=session_id, user_id=user_id, expected_revision=1)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_delete_chat_session_access_denied(
        self,
        use_case: DeleteChatSessionUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat session deletion when user doesn't have access."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        other_user_id = uuid.uuid4()
        request = DeleteChatSessionUseCaseRequest(session_id=session_id, user_id=other_user_id, expected_revision=1)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_delete_chat_session_failure(
        self,
        use_case: DeleteChatSessionUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat session deletion when database command returns success=False."""
        from unittest.mock import AsyncMock

        # Setup - add session
        await uow.chat_session_command.create_session(sample_session)

        # Override conditional delete to return False.
        uow.chat_session_command.delete_session_for_user = AsyncMock(
            spec=uow.chat_session_command.delete_session_for_user, return_value=False
        )

        request = DeleteChatSessionUseCaseRequest(session_id=session_id, user_id=user_id, expected_revision=1)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)
        assert exc_info.value.error_code == ChatErrorCode.GENERAL
