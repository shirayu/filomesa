"""Tests for Chat Domain Service."""

import pytest
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.chat.chat_completion import Choice

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from tests.unit.stubs.domain_services import StubChatService


class TestChatDomainService:
    """Test cases for ChatDomainService."""

    @pytest.fixture
    def chat_service_stub(self) -> StubChatService:
        """Provide stub chat service."""
        return StubChatService()

    @pytest.fixture
    def chat_domain_service(self, chat_service_stub: StubChatService) -> ChatDomainService:
        """ChatDomainService instance with stubbed dependencies."""
        return ChatDomainService(chat_service_stub)

    @pytest.fixture
    def sample_model(self) -> Model:
        """Sample model for testing."""
        return Model(
            id="gpt-4",
            object="model",
            created=1234567890,
            owned_by="openai",
        )

    @pytest.fixture
    def sample_chat_completion(self) -> ChatCompletionResult:
        """Sample chat completion for testing."""
        return ChatCompletionResult.model_validate(
            ChatCompletion(
                id="chatcmpl-123",
                object="chat.completion",
                created=1234567890,
                model="gpt-4",
                choices=[
                    Choice(
                        index=0,
                        message=ChatCompletionMessage(
                            role="assistant",
                            content="Hello! How can I help you?",
                        ),
                        finish_reason="stop",
                    )
                ],
            ).model_dump()
        )

    @pytest.mark.asyncio
    async def test_get_available_models(
        self,
        chat_domain_service: ChatDomainService,
        chat_service_stub: StubChatService,
        sample_model: Model,
    ) -> None:
        """Test getting available models."""
        chat_service_stub.set_models([sample_model])

        result = await chat_domain_service.get_available_models()

        assert result == [sample_model]
        chat_service_stub.get_available_models_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_available_models_empty_list(
        self,
        chat_domain_service: ChatDomainService,
        chat_service_stub: StubChatService,
    ) -> None:
        """Test getting available models when list is empty."""
        chat_service_stub.set_models([])

        result = await chat_domain_service.get_available_models()

        assert result == []
        chat_service_stub.get_available_models_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_chat_completion_non_streaming(
        self,
        chat_domain_service: ChatDomainService,
        chat_service_stub: StubChatService,
        sample_chat_completion: ChatCompletionResult,
    ) -> None:
        """Test creating non-streaming chat completion."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
        )
        chat_service_stub.set_completion_response(sample_chat_completion)

        result = await chat_domain_service.create_chat_completion(request)

        assert result == sample_chat_completion
        chat_service_stub.complete_chat_calls.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_create_chat_completion_empty_messages(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Test creating chat completion with empty messages."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[],
            stream=False,
        )

        with pytest.raises(AppException) as exc_info:
            await chat_domain_service.create_chat_completion(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED
        assert (exc_info.value.message or "").startswith("Chat messages cannot be empty")

    @pytest.mark.asyncio
    async def test_create_chat_completion_missing_model(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Test creating chat completion with missing model."""
        request = ChatCompletionRequest(
            model="",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
        )

        with pytest.raises(AppException) as exc_info:
            await chat_domain_service.create_chat_completion(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED
        assert (exc_info.value.message or "").startswith("Chat model is required")

    @pytest.mark.asyncio
    async def test_create_chat_completion_with_multiple_messages(
        self,
        chat_domain_service: ChatDomainService,
        chat_service_stub: StubChatService,
        sample_chat_completion: ChatCompletionResult,
    ) -> None:
        """Test creating chat completion with multiple messages."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.SYSTEM, text_content="You are a helpful assistant."),
                ProviderMessage(role=MessageRole.USER, text_content="Hello"),
                ProviderMessage(role=MessageRole.ASSISTANT, text_content="Hi there!"),
                ProviderMessage(role=MessageRole.USER, text_content="How are you?"),
            ],
            stream=False,
        )
        chat_service_stub.set_completion_response(sample_chat_completion)

        result = await chat_domain_service.create_chat_completion(request)

        assert result == sample_chat_completion
        chat_service_stub.complete_chat_calls.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_create_chat_completion_with_optional_params(
        self,
        chat_domain_service: ChatDomainService,
        chat_service_stub: StubChatService,
        sample_chat_completion: ChatCompletionResult,
    ) -> None:
        """Test creating chat completion with optional parameters."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
            temperature=0.7,
            max_tokens=100,
            top_p=0.9,
            frequency_penalty=0.5,
            presence_penalty=0.3,
        )
        chat_service_stub.set_completion_response(sample_chat_completion)

        result = await chat_domain_service.create_chat_completion(request)

        assert result == sample_chat_completion
        chat_service_stub.complete_chat_calls.assert_called_once_with(request)
