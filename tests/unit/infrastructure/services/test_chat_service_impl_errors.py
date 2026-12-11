"""Tests for ChatServiceImpl error handling."""

from unittest.mock import MagicMock

import pytest
from openai import APIError, APITimeoutError, BadRequestError, RateLimitError

from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from tests.unit.stubs.openai import StubOpenAIClient


class TestChatServiceImplErrors:
    """Test error handling in ChatServiceImpl."""

    @pytest.fixture
    def sample_request(self):
        """Sample chat completion request."""
        return ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
        )

    @pytest.fixture
    def mock_response(self):
        """Mock httpx2 Response."""
        response = MagicMock()
        response.request = MagicMock()
        return response

    @pytest.mark.asyncio
    async def test_complete_chat_rate_limit_error(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_request: ChatCompletionRequest,
        mock_response: MagicMock,
    ) -> None:
        """Test chat completion raises AppException with OPENAI_RATE_LIMIT on rate limit."""
        openai_stub.chat.completions.set_side_effect(
            RateLimitError("Rate limit exceeded", response=mock_response, body=None)
        )

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(sample_request)

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_RATE_LIMIT
        assert "Rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_complete_chat_timeout_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_request: ChatCompletionRequest
    ) -> None:
        """Test chat completion raises AppException with OPENAI_TIMEOUT on timeout."""
        mock_request = MagicMock()
        openai_stub.chat.completions.set_side_effect(APITimeoutError(request=mock_request))

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(sample_request)

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT

    @pytest.mark.asyncio
    async def test_complete_chat_model_unavailable_error(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_request: ChatCompletionRequest,
        mock_response: MagicMock,
    ) -> None:
        """Test chat completion raises AppException with MODEL_UNAVAILABLE on model error."""
        openai_stub.chat.completions.set_side_effect(
            BadRequestError("The model 'gpt-4' does not exist", response=mock_response, body=None)
        )

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(sample_request)

        assert exc_info.value.error_code == ChatErrorCode.MODEL_UNAVAILABLE
        assert "model" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_complete_chat_bad_request_non_model_error(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_request: ChatCompletionRequest,
        mock_response: MagicMock,
    ) -> None:
        """Test chat completion raises AppException with OPENAI_ERROR on bad request."""
        openai_stub.chat.completions.set_side_effect(
            BadRequestError("Invalid parameter: temperature must be between 0 and 2", response=mock_response, body=None)
        )

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(sample_request)

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR
        assert "Invalid parameter" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_complete_chat_api_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_request: ChatCompletionRequest
    ) -> None:
        """Test chat completion raises AppException with OPENAI_ERROR on generic API error."""
        mock_request = MagicMock()
        openai_stub.chat.completions.set_side_effect(
            APIError("OpenAI service unavailable", request=mock_request, body=None)
        )

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(sample_request)

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR
        assert "OpenAI service unavailable" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_complete_chat_unexpected_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_request: ChatCompletionRequest
    ) -> None:
        """Test chat completion raises AppException with INTERNAL_ERROR on unexpected error."""
        openai_stub.chat.completions.set_side_effect(ValueError("Unexpected error"))

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(sample_request)

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "Failed to complete chat" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_available_models_rate_limit_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, mock_response: MagicMock
    ) -> None:
        """Test get_available_models raises AppException with OPENAI_RATE_LIMIT on rate limit."""
        openai_stub.models.set_side_effect(RateLimitError("Rate limit exceeded", response=mock_response, body=None))

        with pytest.raises(AppException) as exc_info:
            await chat_service.get_available_models()

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_RATE_LIMIT
        assert "Rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_available_models_timeout_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test get_available_models raises AppException with OPENAI_TIMEOUT on timeout."""
        mock_request = MagicMock()
        openai_stub.models.set_side_effect(APITimeoutError(request=mock_request))

        with pytest.raises(AppException) as exc_info:
            await chat_service.get_available_models()

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT

    @pytest.mark.asyncio
    async def test_get_available_models_api_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test get_available_models raises AppException with OPENAI_ERROR on API error."""
        mock_request = MagicMock()
        openai_stub.models.set_side_effect(APIError("OpenAI service unavailable", request=mock_request, body=None))

        with pytest.raises(AppException) as exc_info:
            await chat_service.get_available_models()

        assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR
        assert "OpenAI service unavailable" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_available_models_unexpected_error(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test get_available_models raises AppException with INTERNAL_ERROR on unexpected error."""
        openai_stub.models.set_side_effect(ValueError("Unexpected error"))

        with pytest.raises(AppException) as exc_info:
            await chat_service.get_available_models()

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "Failed to list models" in str(exc_info.value)
