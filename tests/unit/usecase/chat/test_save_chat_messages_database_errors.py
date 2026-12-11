"""Tests for SaveChatMessagesUseCase database error handling."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages import (
    SaveChatMessagesUseCase,
    SaveChatMessagesUseCaseRequest,
)
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.unit.stubs.chat_message_repositories import (
    StubChatMessageCommandRepository,
    StubChatMessageQueryRepository,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _FailingChatMessageCommandRepository(StubChatMessageCommandRepository):
    def __init__(self, query_repo: StubChatMessageQueryRepository, *, fail_on_call: int) -> None:
        super().__init__(query_repo)
        self._fail_on_call = fail_on_call
        self._call_count = 0

    async def add_session_message(self, session_id: SessionId, message: ChatMessage) -> ChatMessage:
        self._call_count += 1
        if self._call_count == self._fail_on_call:
            raise RuntimeError("message repository failed")
        return await super().add_session_message(session_id, message)


class _TransactionalFailingUnitOfWork(StubUnitOfWork):
    def __init__(self, *, fail_on_message_call: int) -> None:
        super().__init__()
        self._chat_message_command = _FailingChatMessageCommandRepository(
            self._chat_message_query,
            fail_on_call=fail_on_message_call,
        )
        self._message_snapshot: dict[uuid.UUID, ChatMessage] = {}
        self._session_snapshot: dict[SessionId, ChatSession] = {}

    async def __aenter__(self) -> _TransactionalFailingUnitOfWork:
        self._message_snapshot = dict(self._chat_message_query._messages)
        self._session_snapshot = dict(self._chat_session_query._sessions)
        return self

    async def rollback(self) -> None:
        await super().rollback()
        self._chat_message_query._messages.clear()
        self._chat_message_query._messages.update(self._message_snapshot)
        self._chat_session_query._sessions.clear()
        self._chat_session_query._sessions.update(self._session_snapshot)


class TestSaveChatMessagesDatabaseErrors:
    """Test database error handling in SaveChatMessagesUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> SaveChatMessagesUseCase:
        """Create SaveChatMessagesUseCase instance."""
        from unittest.mock import AsyncMock

        from filomesa.domain.services.media_storage import MediaStorageInterface

        mock_storage = AsyncMock(spec=MediaStorageInterface)
        return SaveChatMessagesUseCase(unit_of_work=uow, storage=mock_storage, media_settings=MediaSettings())

    @pytest.fixture
    def sample_messages(self) -> list[ChatMessage]:
        """Sample chat messages."""
        m1 = make_text_message(MessageRole.USER, "Hello", message_id=uuid.uuid4())
        m1.created_at = datetime.now(UTC)
        m2 = make_text_message(MessageRole.ASSISTANT, "Hi there!", message_id=uuid.uuid4())
        m2.created_at = datetime.now(UTC)
        return [m1, m2]

    @pytest.mark.asyncio
    async def test_repository_error_rolls_back_intermediate_message_and_session_touch(
        self,
        sample_messages: list[ChatMessage],
    ) -> None:
        """A mid-batch repository failure must not leave a half-saved transcript."""
        from unittest.mock import AsyncMock

        from filomesa.domain.services.media_storage import MediaStorageInterface

        mock_storage = AsyncMock(spec=MediaStorageInterface)
        uow = _TransactionalFailingUnitOfWork(fail_on_message_call=2)
        use_case = SaveChatMessagesUseCase(unit_of_work=uow, storage=mock_storage, media_settings=MediaSettings())
        user_id = uuid.uuid4()
        session_id = uuid.uuid4()
        original_last_activity = datetime(2026, 1, 1, tzinfo=UTC)
        existing_session = ChatSession(
            id=session_id,
            user_id=user_id,
            title="Existing",
            created_at=original_last_activity,
            last_activity=original_last_activity,
            metadata=ChatSessionMetadata(message_count=0, models_used=["gpt-4o"]),
        )
        await uow.chat_session_command.create_session(existing_session)

        with pytest.raises(RuntimeError, match="message repository failed"):
            await use_case.execute(
                SaveChatMessagesUseCaseRequest(
                    messages=sample_messages,
                    user_id=user_id,
                    caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                    session_id=session_id,
                    expected_revision=1,
                    session_title=None,
                )
            )

        uow.assert_not_committed()
        uow.assert_rolled_back()
        messages = await uow.chat_message_query.list_session_messages(
            session_id,
            offset=0,
            limit=None,
            order="asc",
        )
        session = await uow.chat_session_query.get_session_by_id(session_id)
        assert messages == []
        assert session == existing_session
        assert session is not None
        assert session.last_activity == original_last_activity
