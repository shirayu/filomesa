"""Unit tests for SearchChatMessagesUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.usecase.chat.search_chat_messages import (
    SearchChatMessagesUseCase,
    SearchChatMessagesUseCaseRequest,
)
from tests.unit.stubs.chat_message_repositories import StubChatMessageQueryRepository
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class FailingChatMessageQueryRepository(StubChatMessageQueryRepository):
    """Stub that raises on search to exercise error handling."""

    async def search_session_messages(
        self,
        session_id: uuid.UUID,
        query: list[str],
        role: MessageRole | None = None,
        target: MessageSearchTarget | None = None,
        offset: int = 0,
        limit: int = 50,
    ):
        raise RuntimeError("search failed")

    async def count_search_results(
        self,
        session_id: uuid.UUID,
        query: list[str],
        role: MessageRole | None = None,
        target: MessageSearchTarget | None = None,
    ) -> int:
        raise RuntimeError("count failed")


class TestSearchChatMessagesUseCase:
    """Verify SearchChatMessagesUseCase behavior."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Provide stub UnitOfWork."""
        return StubUnitOfWork()

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        return uuid.uuid4()

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        return uuid.uuid4()

    @pytest.fixture
    def sample_session(self, session_id: uuid.UUID, user_id: uuid.UUID) -> ChatSession:
        now = datetime.now(UTC)
        return ChatSession(
            id=session_id,
            user_id=user_id,
            title="Search session",
            created_at=now,
            last_activity=now,
        )

    @pytest.mark.asyncio
    async def test_search_messages_returns_results(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Happy path: matches are returned and query is trimmed."""
        await uow.chat_session_command.create_session(sample_session)
        message_newest = make_text_message(
            MessageRole.USER, "hello newest", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        message_newest.created_at = datetime(2024, 1, 2, tzinfo=UTC)
        message_old = make_text_message(
            MessageRole.ASSISTANT, "old hello message", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        message_old.created_at = datetime(2024, 1, 1, tzinfo=UTC)
        unrelated = make_text_message(
            MessageRole.USER, "nothing to see", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        unrelated.created_at = datetime(2024, 1, 3, tzinfo=UTC)
        await uow.chat_message_command.add_session_message(session_id, message_newest)
        await uow.chat_message_command.add_session_message(session_id, message_old)
        await uow.chat_message_command.add_session_message(session_id, unrelated)

        chat_message_query = uow.chat_message_search
        use_case = SearchChatMessagesUseCase(uow)
        request = SearchChatMessagesUseCaseRequest(
            session_id=session_id,
            user_id=user_id,
            query=["hello"],
            offset=0,
            limit=10,
        )

        response = await use_case.execute(request)

        assert response.total_count == 2
        assert [msg.id for msg in response.messages] == [message_newest.id, message_old.id]
        args, _ = chat_message_query.search_session_messages_calls.get_last_call_args()
        assert args == (session_id, ["hello"], None, None, 0, 10)
        args, _ = chat_message_query.count_search_results_calls.get_last_call_args()
        assert args == (session_id, ["hello"], None, None)

    @pytest.mark.asyncio
    async def test_search_messages_applies_role_filter(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Role filter and pagination params propagate to repository."""
        await uow.chat_session_command.create_session(sample_session)
        target = make_text_message(
            MessageRole.ASSISTANT, "hello assistant", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        target.created_at = datetime(2024, 1, 1, tzinfo=UTC)
        other = make_text_message(
            MessageRole.USER, "hello user", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        other.created_at = datetime(2024, 1, 2, tzinfo=UTC)
        await uow.chat_message_command.add_session_message(session_id, target)
        await uow.chat_message_command.add_session_message(session_id, other)

        chat_message_query = uow.chat_message_search
        use_case = SearchChatMessagesUseCase(uow)
        request = SearchChatMessagesUseCaseRequest(
            session_id=session_id,
            user_id=user_id,
            query=["hello"],
            role=MessageRole.ASSISTANT,
            offset=0,
            limit=5,
        )

        response = await use_case.execute(request)

        assert response.total_count == 1
        assert response.messages[0].role == MessageRole.ASSISTANT
        args, _ = chat_message_query.search_session_messages_calls.get_last_call_args()
        assert args == (session_id, ["hello"], MessageRole.ASSISTANT, None, 0, 5)
        args, _ = chat_message_query.count_search_results_calls.get_last_call_args()
        assert args == (session_id, ["hello"], MessageRole.ASSISTANT, None)

    @pytest.mark.asyncio
    async def test_empty_query_raises_app_exception(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Empty query raises validation error and skips repository calls."""
        await uow.chat_session_command.create_session(sample_session)
        chat_message_query = uow.chat_message_search
        use_case = SearchChatMessagesUseCase(uow)
        request = SearchChatMessagesUseCaseRequest(session_id=session_id, user_id=user_id, query=[])

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SEARCH_QUERY_EMPTY
        chat_message_query.search_session_messages_calls.assert_not_called()
        chat_message_query.count_search_results_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_session_access_denied(
        self,
        uow: StubUnitOfWork,
        session_id: uuid.UUID,
    ) -> None:
        """User cannot search sessions owned by others."""
        owner_id = uuid.uuid4()
        other_user_id = uuid.uuid4()
        now = datetime.now(UTC)
        foreign_session = ChatSession(
            id=session_id,
            user_id=owner_id,
            title="foreign",
            created_at=now,
            last_activity=now,
        )
        await uow.chat_session_command.create_session(foreign_session)
        chat_message_query = uow.chat_message_search
        use_case = SearchChatMessagesUseCase(uow)
        request = SearchChatMessagesUseCaseRequest(session_id=session_id, user_id=other_user_id, query=["hello"])

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND
        chat_message_query.search_session_messages_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_repository_error_is_wrapped(
        self,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Repository errors are wrapped with SEARCH_FAILED code."""
        await uow.chat_session_command.create_session(sample_session)
        failing_repo = FailingChatMessageQueryRepository()
        uow._chat_message_query = failing_repo
        use_case = SearchChatMessagesUseCase(uow)
        request = SearchChatMessagesUseCaseRequest(session_id=session_id, user_id=user_id, query=["hello"])

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SEARCH_FAILED
