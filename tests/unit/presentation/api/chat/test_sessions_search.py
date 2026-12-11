"""Tests for search_chat_messages endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult
from filomesa.domain.value_objects.content_part import ContentPartType, TextAttachmentPart, TextPart
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.api.chat_sessions_detail import search_all_chat_messages, search_chat_messages
from filomesa.presentation.schemas.requests.chat import SearchAllChatMessagesRequest, SearchChatMessagesRequest
from filomesa.presentation.schemas.responses.chat import ChatMessageResponse, SearchChatMessagesResponse
from filomesa.usecase.chat.search_all_chat_messages import (
    SearchAllChatMessagesUseCase,
    SearchAllChatMessagesUseCaseResponse,
)
from filomesa.usecase.chat.search_chat_messages import (
    SearchChatMessagesUseCase,
    SearchChatMessagesUseCaseResponse,
)
from tests.unit.stubs.message_factory import make_text_message


class TestSearchChatMessagesEndpoint:
    """Validate request wiring and response mapping."""

    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        """Mock SearchChatMessagesUseCase."""
        return AsyncMock(spec=SearchChatMessagesUseCase)

    @pytest.fixture
    def sample_messages(self, sample_user: User) -> list[ChatMessage]:
        """Sample messages returned from use case."""
        assert sample_user.id is not None
        session_id = uuid.uuid4()
        m1 = make_text_message(
            MessageRole.USER, "hello world", message_id=uuid.uuid4(), session_id=session_id, user_id=sample_user.id
        )
        m1.generation_request = GenerationRequestSnapshot(model="gpt")
        m1.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=10))
        m1.created_at = datetime.now(UTC)
        m2 = make_text_message(
            MessageRole.ASSISTANT,
            "response body",
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=sample_user.id,
        )
        m2.generation_request = GenerationRequestSnapshot(model="gpt")
        m2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=12))
        m2.created_at = datetime.now(UTC)
        return [m1, m2]

    @pytest.mark.asyncio
    async def test_search_chat_messages_builds_response(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
        sample_messages: list[ChatMessage],
    ) -> None:
        """Endpoint should map request params and serialize messages."""
        assert sample_user.id is not None
        session_id = uuid.uuid4()
        mock_usecase.execute.return_value = SearchChatMessagesUseCaseResponse(
            media_part_metadata={},
            messages=sample_messages,
            total_count=2,
        )

        response: SearchChatMessagesResponse = await search_chat_messages(
            session_id=session_id,
            search_request=SearchChatMessagesRequest(q=["hello"], role=MessageRole.USER, offset=3, limit=5),
            current_user=sample_user,
            usecase=mock_usecase,
        )

        assert response.total_count == 2
        assert response.offset == 3
        assert response.limit == 5
        assert len(response.results) == 2
        assert response.results[0].message.parts == sample_messages[0].parts
        assert response.results[0].snippet == sample_messages[0].text_content
        assert response.results[0].message.generation_request == sample_messages[0].generation_request
        assert response.results[0].message.generation_result == sample_messages[0].generation_result
        mock_usecase.execute.assert_awaited_once()
        request = mock_usecase.execute.await_args[0][0]
        assert request.session_id == session_id
        assert request.user_id == sample_user.id
        assert request.query == ["hello"]
        assert request.role == MessageRole.USER
        assert request.offset == 3
        assert request.limit == 5

    @pytest.mark.asyncio
    async def test_search_chat_messages_snippet_includes_attachment_text(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """The snippet is derived from extract_search_text (parts + attachment text), while
        the message's own parts are left untouched (ChatMessageResponse has no text_content)."""
        assert sample_user.id is not None
        session_id = uuid.uuid4()
        message = ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.USER,
            parts=[
                TextPart(type=ContentPartType.TEXT, text="visible body"),
                TextAttachmentPart(
                    type=ContentPartType.TEXT_ATTACHMENT,
                    filename="notes.txt",
                    text="attached-only content",
                ),
            ],
            session_id=session_id,
            user_id=sample_user.id,
        )
        mock_usecase.execute.return_value = SearchChatMessagesUseCaseResponse(
            media_part_metadata={},
            messages=[message],
            total_count=1,
        )

        response: SearchChatMessagesResponse = await search_chat_messages(
            session_id=session_id,
            search_request=SearchChatMessagesRequest(q=["attached-only"], offset=0, limit=10),
            current_user=sample_user,
            usecase=mock_usecase,
        )

        result = response.results[0]
        assert "attached-only content" in result.snippet
        assert "visible body" in result.snippet
        assert result.message.parts == message.parts
        assert not hasattr(result.message, "text_content")

    def test_chat_message_response_has_no_text_content_field(self) -> None:
        """Fixes the schema so text_content cannot silently reappear on the API wire type."""
        assert "text_content" not in ChatMessageResponse.model_fields

    @pytest.mark.asyncio
    async def test_search_chat_messages_preserves_special_characters(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Search terms with symbols should be passed through unmodified."""
        assert sample_user.id is not None
        session_id = uuid.uuid4()
        mock_usecase.execute.return_value = SearchChatMessagesUseCaseResponse(
            messages=[], total_count=0, media_part_metadata={}
        )

        query_with_plus = ["1", "+", "1"]
        await search_chat_messages(
            session_id=session_id,
            search_request=SearchChatMessagesRequest(q=query_with_plus, offset=0, limit=10),
            current_user=sample_user,
            usecase=mock_usecase,
        )

        mock_usecase.execute.assert_awaited_once()
        built_request = mock_usecase.execute.await_args[0][0]
        assert built_request.query == query_with_plus

    @pytest.mark.asyncio
    async def test_search_rejects_limit_over_200(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Request validation should reject limit > 200."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError) as exc_info:
            SearchChatMessagesRequest(q=["test"], offset=0, limit=201)

        errors = exc_info.value.errors()
        assert any(error["type"] == "less_than_equal" and error["loc"] == ("limit",) for error in errors)

    @pytest.mark.asyncio
    async def test_search_requires_list_query(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """Request validation should require q to be a list."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError) as exc_info:
            SearchChatMessagesRequest(q="test string", offset=0, limit=10)  # pyright: ignore[reportArgumentType]  # Testing validation error

        errors = exc_info.value.errors()
        assert any(error["type"] == "list_type" and error["loc"] == ("q",) for error in errors)


class TestSearchAllChatMessagesEndpoint:
    """Validate request wiring and response mapping for the cross-session search.

    Scope is deliberately limited to the handler's own wiring: argument mapping
    and pagination echo-back. Schema agreement with the generated client and the
    search UI itself stay with the E2E suite.
    """

    @pytest.fixture
    def mock_usecase(self) -> AsyncMock:
        return AsyncMock(spec=SearchAllChatMessagesUseCase)

    @pytest.mark.asyncio
    async def test_maps_request_fields_onto_the_use_case_request(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        assert sample_user.id is not None
        mock_usecase.execute.return_value = SearchAllChatMessagesUseCaseResponse(
            results=[], total_count=0, media_part_metadata={}
        )

        await search_all_chat_messages(
            search_request=SearchAllChatMessagesRequest(
                q=["needle", "haystack"],
                role=MessageRole.ASSISTANT,
                offset=7,
                limit=25,
            ),
            current_user=sample_user,
            usecase=mock_usecase,
        )

        mock_usecase.execute.assert_awaited_once()
        request = mock_usecase.execute.await_args[0][0]
        assert request.user_id == sample_user.id
        assert request.query == ["needle", "haystack"]
        assert request.role == MessageRole.ASSISTANT
        assert request.offset == 7
        assert request.limit == 25

    @pytest.mark.asyncio
    async def test_returns_each_hit_with_its_owning_session(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        assert sample_user.id is not None
        first_session = uuid.uuid4()
        second_session = uuid.uuid4()
        first = make_text_message(
            MessageRole.USER,
            "needle in the first session",
            message_id=uuid.uuid4(),
            session_id=first_session,
            user_id=sample_user.id,
        )
        second = make_text_message(
            MessageRole.ASSISTANT,
            "needle in the second session",
            message_id=uuid.uuid4(),
            session_id=second_session,
            user_id=sample_user.id,
        )
        mock_usecase.execute.return_value = SearchAllChatMessagesUseCaseResponse(
            media_part_metadata={},
            results=[
                CrossSessionChatMessageSearchResult(message=first, session_title="First"),
                CrossSessionChatMessageSearchResult(message=second, session_title=None),
            ],
            total_count=2,
        )

        response = await search_all_chat_messages(
            search_request=SearchAllChatMessagesRequest(q=["needle"], offset=0, limit=10),
            current_user=sample_user,
            usecase=mock_usecase,
        )

        assert [result.session_id for result in response.results] == [first_session, second_session]
        assert [result.session_title for result in response.results] == ["First", None]
        assert response.results[0].snippet == first.text_content

    @pytest.mark.asyncio
    async def test_echoes_the_requested_pagination_window(
        self,
        mock_usecase: AsyncMock,
        sample_user: User,
    ) -> None:
        """The response window must describe the request, not the size of the page returned."""
        assert sample_user.id is not None
        mock_usecase.execute.return_value = SearchAllChatMessagesUseCaseResponse(
            results=[], total_count=42, media_part_metadata={}
        )

        response = await search_all_chat_messages(
            search_request=SearchAllChatMessagesRequest(q=["needle"], offset=20, limit=5),
            current_user=sample_user,
            usecase=mock_usecase,
        )

        assert response.offset == 20
        assert response.limit == 5
        assert response.total_count == 42
        assert response.results == []
