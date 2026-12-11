"""Tests for UpdateChatSessionTitleUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.usecase.chat.update_chat_session_title import (
    UpdateChatSessionTitleUseCase,
    UpdateChatSessionTitleUseCaseRequest,
    UpdateChatSessionTitleUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestUpdateChatSessionTitleUseCase:
    """Test cases for UpdateChatSessionTitleUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> UpdateChatSessionTitleUseCase:
        """Create UpdateChatSessionTitleUseCase instance."""
        return UpdateChatSessionTitleUseCase(uow=uow)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.uuid4()

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        """Sample session ID."""
        return uuid.uuid4()

    @pytest.fixture
    def sample_session(self, session_id: uuid.UUID, user_id: uuid.UUID) -> ChatSession:
        """Sample chat session."""
        return ChatSession(
            id=session_id,
            user_id=user_id,
            title="Old Title",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )

    @pytest.mark.asyncio
    async def test_update_title_success(
        self,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test successful title update."""
        # Setup - add session to stub repository
        await uow.chat_session_command.create_session(sample_session)

        new_title = "New Title"
        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=user_id, title=new_title, expected_revision=1
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, UpdateChatSessionTitleUseCaseResponse)
        assert result.session.title == new_title
        assert result.session.id == session_id
        assert result.evidence.mutation_id == PersistedMutationId.UPDATE_TITLE
        assert result.evidence.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_TITLE_API
        assert result.evidence.persisted_step_kind == PersistedMutationStepKind.TITLE_UPDATE
        assert result.evidence.source == PersistedMutationRevisionBatonSource.UPDATED_SESSION

        # Verify commit was called
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_update_title_with_whitespace_trim(
        self,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test title update trims whitespace."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        title_with_whitespace = "  New Title  "
        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=user_id, title=title_with_whitespace, expected_revision=1
        )

        # Execute
        result = await use_case.execute(request)

        # Verify title was trimmed
        assert result.session.title == "New Title"

    @pytest.mark.asyncio
    async def test_update_title_classifies_lost_conditional_update_as_conflict(
        self,
        monkeypatch: pytest.MonkeyPatch,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """A title update cannot silently overwrite a concurrently advanced session."""
        await uow.chat_session_command.create_session(sample_session)

        async def lose_update_after_concurrent_update(*args: object, **kwargs: object) -> None:
            await uow.chat_session_command.update_session(sample_session.model_copy(update={"revision": 2}))
            return None

        monkeypatch.setattr(uow.chat_session_command, "update_session_for_user", lose_update_after_concurrent_update)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                UpdateChatSessionTitleUseCaseRequest(
                    session_id=session_id,
                    user_id=user_id,
                    title="Concurrent title",
                    expected_revision=1,
                )
            )

        assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
        uow.assert_not_committed()
        uow.assert_rolled_back()

    @pytest.mark.asyncio
    async def test_update_title_session_not_found(
        self, use_case: UpdateChatSessionTitleUseCase, user_id: uuid.UUID, session_id: uuid.UUID
    ) -> None:
        """Test title update when session not found."""
        # Setup - no session in repository
        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=user_id, title="New Title", expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_update_title_access_denied(
        self,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test title update when user doesn't have access."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        other_user_id = uuid.uuid4()
        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=other_user_id, title="New Title", expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_update_title_empty_title(
        self,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test title update with empty title."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=user_id, title="", expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED

    @pytest.mark.asyncio
    async def test_update_title_whitespace_only(
        self,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test title update with whitespace-only title."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=user_id, title="   ", expected_revision=1
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED

    @pytest.mark.asyncio
    async def test_update_title_long_title(
        self,
        use_case: UpdateChatSessionTitleUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test title update with long title."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        long_title = "A" * 500  # Very long title
        request = UpdateChatSessionTitleUseCaseRequest(
            session_id=session_id, user_id=user_id, title=long_title, expected_revision=1
        )

        # Execute
        result = await use_case.execute(request)

        # Verify it accepts long titles
        assert result.session.title == long_title
