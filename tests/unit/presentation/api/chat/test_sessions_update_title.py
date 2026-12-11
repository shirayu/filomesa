"""Tests for update chat session title endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.presentation.api.chat_sessions_list import update_chat_session_title
from filomesa.presentation.schemas.requests.chat import UpdateChatSessionTitleRequest
from filomesa.usecase.chat import UpdateChatSessionTitleUseCase, UpdateChatSessionTitleUseCaseResponse
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence


class TestUpdateChatSessionTitleEndpoint:
    """Test cases for update chat session title endpoint."""

    @pytest.fixture
    def mock_update_title_usecase(self) -> AsyncMock:
        """Mock update title use case."""
        return AsyncMock(spec=UpdateChatSessionTitleUseCase)

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        """Sample session ID."""
        return uuid.uuid4()

    @pytest.fixture
    def sample_session(self, session_id: uuid.UUID, sample_user: User) -> ChatSession:
        """Sample chat session."""
        assert sample_user.id is not None
        return ChatSession(
            id=session_id,
            user_id=sample_user.id,
            title="Updated Title",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )

    @pytest.mark.asyncio
    async def test_update_title_success(
        self,
        mock_update_title_usecase: AsyncMock,
        sample_user: User,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test updating session title successfully."""
        # Setup
        request = UpdateChatSessionTitleRequest(title="Updated Title", expected_revision=1)
        mock_update_title_usecase.execute.return_value = UpdateChatSessionTitleUseCaseResponse(
            session=sample_session,
            evidence=make_persisted_mutation_evidence(
                session_id=sample_session.id,
                session_revision=sample_session.revision,
                mutation_id=PersistedMutationId.UPDATE_TITLE,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_TITLE_API,
            ),
        )

        # Execute
        result = await update_chat_session_title(session_id, request, sample_user, mock_update_title_usecase)

        # Verify
        assert result.session.id == session_id
        assert result.session.title == "Updated Title"
        assert result.session.user_id == sample_user.id

        # Verify use case was called correctly
        mock_update_title_usecase.execute.assert_called_once()
        call_args = mock_update_title_usecase.execute.call_args[0][0]
        assert call_args.session_id == session_id
        assert call_args.user_id == sample_user.id
        assert call_args.title == "Updated Title"
        assert call_args.expected_revision == 1

    @pytest.mark.asyncio
    async def test_update_title_session_not_found(
        self, mock_update_title_usecase: AsyncMock, sample_user: User, session_id: uuid.UUID
    ) -> None:
        """Test updating title when session not found."""
        # Setup
        request = UpdateChatSessionTitleRequest(title="New Title", expected_revision=1)
        mock_update_title_usecase.execute.side_effect = AppException(
            ChatErrorCode.SESSION_NOT_FOUND, "Chat session not found"
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await update_chat_session_title(session_id, request, sample_user, mock_update_title_usecase)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_update_title_access_denied(
        self, mock_update_title_usecase: AsyncMock, sample_user: User, session_id: uuid.UUID
    ) -> None:
        """Test updating title when user doesn't have access."""
        # Setup
        request = UpdateChatSessionTitleRequest(title="New Title", expected_revision=1)
        mock_update_title_usecase.execute.side_effect = AppException(
            ChatErrorCode.SESSION_NOT_FOUND, "Chat session not found"
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await update_chat_session_title(session_id, request, sample_user, mock_update_title_usecase)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_update_title_whitespace_only(self, sample_user: User, session_id: uuid.UUID) -> None:
        """Test updating with whitespace-only title raises validation error."""
        # Whitespace-only titles should raise validation error
        with pytest.raises(Exception) as exc_info:
            UpdateChatSessionTitleRequest(title="   ", expected_revision=1)

        # Verify it's a validation error
        assert "validation error" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_update_title_with_long_title(
        self,
        mock_update_title_usecase: AsyncMock,
        sample_user: User,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test updating with a long title."""
        # Setup
        long_title = "A" * 200
        request = UpdateChatSessionTitleRequest(title=long_title, expected_revision=1)

        assert sample_user.id is not None
        updated_session = ChatSession(
            id=session_id,
            user_id=sample_user.id,
            title=long_title,
            created_at=sample_session.created_at,
            last_activity=sample_session.last_activity,
        )
        mock_update_title_usecase.execute.return_value = UpdateChatSessionTitleUseCaseResponse(
            session=updated_session,
            evidence=make_persisted_mutation_evidence(
                session_id=updated_session.id,
                session_revision=updated_session.revision,
                mutation_id=PersistedMutationId.UPDATE_TITLE,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_TITLE_API,
            ),
        )

        # Execute
        result = await update_chat_session_title(session_id, request, sample_user, mock_update_title_usecase)

        # Verify
        assert result.session.title == long_title

    @pytest.mark.asyncio
    async def test_update_title_with_special_characters(
        self,
        mock_update_title_usecase: AsyncMock,
        sample_user: User,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test updating with special characters in title."""
        # Setup
        special_title = "Test Session: AI & ML Research (2024) - Part #1"
        request = UpdateChatSessionTitleRequest(title=special_title, expected_revision=1)

        assert sample_user.id is not None
        updated_session = ChatSession(
            id=session_id,
            user_id=sample_user.id,
            title=special_title,
            created_at=sample_session.created_at,
            last_activity=sample_session.last_activity,
        )
        mock_update_title_usecase.execute.return_value = UpdateChatSessionTitleUseCaseResponse(
            session=updated_session,
            evidence=make_persisted_mutation_evidence(
                session_id=updated_session.id,
                session_revision=updated_session.revision,
                mutation_id=PersistedMutationId.UPDATE_TITLE,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_TITLE_API,
            ),
        )

        # Execute
        result = await update_chat_session_title(session_id, request, sample_user, mock_update_title_usecase)

        # Verify
        assert result.session.title == special_title
