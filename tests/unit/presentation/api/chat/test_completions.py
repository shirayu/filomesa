"""Tests for chat completion endpoints."""

import uuid
from collections.abc import AsyncGenerator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import Request

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.chat_completions import chat_completions
from filomesa.presentation.schemas.requests.chat_completion import ChatCompletionRequest
from filomesa.usecase.chat import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseResponse,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture

CompletionParams = dict[str, Any]


def _request() -> Request:
    settings = SimpleNamespace(environment="development", error_debug_details_enabled=False)
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    return Request({"type": "http", "path": "/api/chat/completions", "headers": [], "app": app})


class TestChatCompletionsEndpoint:
    """Test cases for chat completions endpoint."""

    @pytest.fixture
    def mock_chat_completion_usecase(self) -> AsyncMock:
        """Mock chat completion use case."""
        return AsyncMock(spec=ChatCompletionUseCase)

    @pytest.fixture
    def sample_completion_params(self) -> CompletionParams:
        """Sample completion parameters."""
        return {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": False,
        }

    @pytest.fixture
    def sample_chat_completion(self) -> ChatCompletion:
        """Sample chat completion response."""
        return ChatCompletion(
            id="chatcmpl-123",
            object="chat.completion",
            created=1234567890,
            model="gpt-4",
            choices=[
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hello! How can I help you?"},
                    "finish_reason": "stop",
                }
            ],
        )

    @pytest.mark.asyncio
    async def test_chat_completions_non_streaming_success(
        self,
        mock_chat_completion_usecase: AsyncMock,
        sample_user: User,
        sample_completion_params: CompletionParams,
        sample_chat_completion: ChatCompletion,
    ) -> None:
        """Test non-streaming chat completion successfully."""
        # Setup
        mock_chat_completion_usecase.execute.return_value = ChatCompletionUseCaseResponse(
            completion=sample_chat_completion,
            is_streaming=False,
        )

        # Execute
        result = await chat_completions(
            ChatCompletionRequest(**sample_completion_params),
            sample_user,
            mock_chat_completion_usecase,
            http_request=_request(),
        )

        # Verify
        assert isinstance(result, ChatCompletion)
        assert result.choices[0]["message"]["content"] == "Hello! How can I help you?"
        mock_chat_completion_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completions_passes_qualified_model_identifier(
        self,
        mock_chat_completion_usecase: AsyncMock,
        sample_user: User,
        sample_chat_completion: ChatCompletion,
    ) -> None:
        """A qualified model is parsed once and passed separately."""
        params: dict[str, Any] = {
            "model": "test-provider/gpt-4",
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": False,
        }

        mock_chat_completion_usecase.execute.return_value = ChatCompletionUseCaseResponse(
            completion=sample_chat_completion,
            is_streaming=False,
        )

        result = await chat_completions(
            ChatCompletionRequest(**params),
            sample_user,
            mock_chat_completion_usecase,
            http_request=_request(),
        )

        assert result == sample_chat_completion
        mock_chat_completion_usecase.execute.assert_called_once()
        usecase_request = mock_chat_completion_usecase.execute.await_args[0][0]
        assert usecase_request.model_identifier.to_wire_value() == "test-provider/gpt-4"
        assert "model" not in usecase_request.completion_params.model_fields_set
        assert "provider" not in (usecase_request.completion_params.model_extra or {})

    @pytest.mark.asyncio
    async def test_chat_completions_streaming_success(
        self,
        mock_chat_completion_usecase: AsyncMock,
        sample_user: User,
        sample_completion_params: CompletionParams,
    ) -> None:
        """Test streaming chat completion successfully."""

        async def mock_stream() -> AsyncGenerator[ChatStreamEvent]:
            yield event_from_sse_fixture("data: chunk1\n\n")
            yield event_from_sse_fixture("data: chunk2\n\n")
            yield event_from_sse_fixture("data: [DONE]\n\n")

        # Setup
        streaming_params = sample_completion_params.copy()
        streaming_params["stream"] = True

        mock_chat_completion_usecase.execute.return_value = ChatCompletionUseCaseResponse(
            completion=mock_stream(),
            is_streaming=True,
        )

        # Execute
        result = await chat_completions(
            ChatCompletionRequest(**streaming_params),
            sample_user,
            mock_chat_completion_usecase,
            http_request=_request(),
        )

        # Verify - result should be StreamingResponse
        from fastapi.responses import StreamingResponse

        assert isinstance(result, StreamingResponse)
        assert result.media_type == "text/event-stream"
        assert result.headers["Cache-Control"] == "no-cache"
        assert result.headers["Connection"] == "keep-alive"
        mock_chat_completion_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completions_with_error(
        self,
        mock_chat_completion_usecase: AsyncMock,
        sample_user: User,
        sample_completion_params: CompletionParams,
    ) -> None:
        """Test chat completion with error."""
        # Setup
        mock_chat_completion_usecase.execute.side_effect = AppException(
            ServerErrorCode.INTERNAL_ERROR, "Failed to complete chat"
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await chat_completions(
                ChatCompletionRequest(**sample_completion_params),
                sample_user,
                mock_chat_completion_usecase,
                http_request=_request(),
            )

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR

    @pytest.mark.asyncio
    async def test_chat_completions_streaming_generator_type(
        self,
        mock_chat_completion_usecase: AsyncMock,
        sample_user: User,
        sample_completion_params: CompletionParams,
    ) -> None:
        """Test that streaming returns proper AsyncGenerator type."""

        async def mock_stream() -> AsyncGenerator[ChatStreamEvent]:
            for i in range(5):
                yield event_from_sse_fixture(f"data: chunk{i}\n\n")
            yield event_from_sse_fixture("data: [DONE]\n\n")

        # Setup
        streaming_params = sample_completion_params.copy()
        streaming_params["stream"] = True

        mock_chat_completion_usecase.execute.return_value = ChatCompletionUseCaseResponse(
            completion=mock_stream(),
            is_streaming=True,
        )

        # Execute
        result = await chat_completions(
            ChatCompletionRequest(**streaming_params),
            sample_user,
            mock_chat_completion_usecase,
            http_request=_request(),
        )

        # Verify
        from fastapi.responses import StreamingResponse

        assert isinstance(result, StreamingResponse)
        # Verify that body_iterator is AsyncGenerator
        assert isinstance(result.body_iterator, AsyncGenerator)

    @pytest.mark.asyncio
    async def test_chat_completions_admin_user(
        self,
        mock_chat_completion_usecase: AsyncMock,
        sample_completion_params: CompletionParams,
        sample_chat_completion: ChatCompletion,
    ) -> None:
        """Test chat completion with admin user."""
        # Setup
        admin_user = User(
            id=uuid.uuid4(),
            username="adminuser",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )

        mock_chat_completion_usecase.execute.return_value = ChatCompletionUseCaseResponse(
            completion=sample_chat_completion,
            is_streaming=False,
        )

        # Execute
        result = await chat_completions(
            ChatCompletionRequest(**sample_completion_params),
            admin_user,
            mock_chat_completion_usecase,
            http_request=_request(),
        )

        # Verify
        assert result == sample_chat_completion
        mock_chat_completion_usecase.execute.assert_called_once()


class TestChatCompletionRequestSchema:
    """Unit tests for ChatCompletionRequest model_validator branches."""

    def test_reject_removed_provider_field_rejects_provider_key(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="provider field is not supported"):
            ChatCompletionRequest.model_validate({"model": "gpt-4", "messages": [], "provider": "openai"})

    def test_reject_removed_provider_field_non_dict_input_returns_empty(self) -> None:
        """Non-dict inputs trigger the not-isinstance branch and return {}; Pydantic then raises on missing fields."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ChatCompletionRequest.model_validate("not-a-dict")
