"""Tests for ChatServiceImpl streaming error handling."""

import json
from unittest.mock import MagicMock

import pytest
from openai import APIError, APITimeoutError, BadRequestError, RateLimitError

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.stubs.openai import StubOpenAIClient


class TestChatServiceImplStreamingErrors:
    """Test streaming error handling in ChatServiceImpl."""

    @pytest.fixture
    def sample_stream_request(self):
        """Sample chat streaming request."""
        return ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=True,
        )

    @pytest.fixture
    def mock_response(self):
        """Mock httpx2 Response."""
        response = MagicMock()
        response.request = MagicMock()
        return response

    @pytest.mark.asyncio
    async def test_stream_chat_rate_limit_error(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_stream_request: ChatStreamRequest,
        mock_response: MagicMock,
    ) -> None:
        """Test streaming chat yields rate limit error in SSE format."""
        openai_stub.chat.completions.set_side_effect(
            RateLimitError("Rate limit exceeded", response=mock_response, body=None)
        )

        chunks: list[str] = []
        async for chunk in chat_service.stream_chat(sample_stream_request):
            chunks.append(serialize_chat_stream_event(chunk))

        assert len(chunks) == 2
        error_chunk = chunks[0]
        assert "data:" in error_chunk
        error_data = json.loads(error_chunk.replace("data: ", "").strip())
        assert error_data["error"]["error_code"] == "error.externalApi.openaiRateLimit"
        assert error_data["error"]["type"] == "rate_limit_error"
        assert "Rate limit exceeded" in error_data["error"]["detail"]
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_timeout_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_stream_request: ChatStreamRequest
    ) -> None:
        """Test streaming chat yields timeout error in SSE format."""
        mock_request = MagicMock()
        openai_stub.chat.completions.set_side_effect(APITimeoutError(request=mock_request))

        chunks: list[str] = []
        async for chunk in chat_service.stream_chat(sample_stream_request):
            chunks.append(serialize_chat_stream_event(chunk))

        assert len(chunks) == 2
        error_chunk = chunks[0]
        error_data = json.loads(error_chunk.replace("data: ", "").strip())
        assert error_data["error"]["error_code"] == "error.externalApi.openaiTimeout"
        assert error_data["error"]["type"] == "timeout_error"
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_model_unavailable_error(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_stream_request: ChatStreamRequest,
        mock_response: MagicMock,
    ) -> None:
        """Test streaming chat yields model unavailable error in SSE format."""
        openai_stub.chat.completions.set_side_effect(
            BadRequestError("The model 'gpt-4' does not exist", response=mock_response, body=None)
        )

        chunks: list[str] = []
        async for chunk in chat_service.stream_chat(sample_stream_request):
            chunks.append(serialize_chat_stream_event(chunk))

        assert len(chunks) == 2
        error_chunk = chunks[0]
        error_data = json.loads(error_chunk.replace("data: ", "").strip())
        assert error_data["error"]["error_code"] == "error.chat.modelUnavailable"
        assert error_data["error"]["type"] == "model_error"
        assert "model" in error_data["error"]["detail"].lower()
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_bad_request_non_model_error(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_stream_request: ChatStreamRequest,
        mock_response: MagicMock,
    ) -> None:
        """Test streaming chat yields API error for non-model bad requests."""
        openai_stub.chat.completions.set_side_effect(
            BadRequestError("Invalid parameter: temperature must be between 0 and 2", response=mock_response, body=None)
        )

        chunks: list[str] = []
        async for chunk in chat_service.stream_chat(sample_stream_request):
            chunks.append(serialize_chat_stream_event(chunk))

        assert len(chunks) == 2
        error_chunk = chunks[0]
        error_data = json.loads(error_chunk.replace("data: ", "").strip())
        assert error_data["error"]["error_code"] == "error.externalApi.openaiError"
        assert error_data["error"]["type"] == "api_error"
        assert "Invalid parameter" in error_data["error"]["detail"]
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_api_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_stream_request: ChatStreamRequest
    ) -> None:
        """Test streaming chat yields API error in SSE format."""
        mock_request = MagicMock()
        openai_stub.chat.completions.set_side_effect(
            APIError("OpenAI service unavailable", request=mock_request, body=None)
        )

        chunks: list[str] = []
        async for chunk in chat_service.stream_chat(sample_stream_request):
            chunks.append(serialize_chat_stream_event(chunk))

        assert len(chunks) == 2
        error_chunk = chunks[0]
        error_data = json.loads(error_chunk.replace("data: ", "").strip())
        assert error_data["error"]["error_code"] == "error.externalApi.openaiError"
        assert error_data["error"]["type"] == "api_error"
        assert "OpenAI service unavailable" in error_data["error"]["detail"]
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_unexpected_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_stream_request: ChatStreamRequest
    ) -> None:
        """Test streaming chat yields internal error for unexpected errors."""
        openai_stub.chat.completions.set_side_effect(ValueError("Unexpected error"))

        chunks: list[str] = []
        async for chunk in chat_service.stream_chat(sample_stream_request):
            chunks.append(serialize_chat_stream_event(chunk))

        assert len(chunks) == 2
        error_chunk = chunks[0]
        error_data = json.loads(error_chunk.replace("data: ", "").strip())
        assert error_data["error"]["error_code"] == "error.server.internalError"
        assert error_data["error"]["type"] == "streaming_error"
        assert error_data["error"]["detail"] == "Unexpected error"
        assert chunks[1] == "data: [DONE]\n\n"
