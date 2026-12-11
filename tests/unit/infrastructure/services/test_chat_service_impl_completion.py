"""Tests for Chat Service Non-Streaming Completion."""

import pytest
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.chat.chat_completion import Choice

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.openai import StubLLMProvider, StubOpenAIClient


class TestChatServiceCompletion:
    """Test cases for ChatServiceImpl non-streaming completion."""

    @pytest.fixture
    def sample_chat_completion(self):
        """Sample chat completion for testing."""
        return ChatCompletion(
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
        )

    @pytest.mark.asyncio
    async def test_complete_chat_success(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_chat_completion: ChatCompletion
    ) -> None:
        """Test chat completion successfully."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        result = await chat_service.complete_chat(request)

        assert result == ChatCompletionResult.model_validate(sample_chat_completion.model_dump())
        assert openai_stub.chat.completions.create_calls.call_count == 1
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        assert "model" in call_kwargs
        assert "messages" in call_kwargs

    @pytest.mark.asyncio
    async def test_complete_chat_resolves_provider_from_registry(
        self, openai_stub: StubOpenAIClient, sample_chat_completion: ChatCompletion
    ) -> None:
        registry = make_provider_registry()
        openai_stub.models.set_response([Model(id="gpt-4", object="model", created=0, owned_by="test")])
        openai_stub.chat.completions.set_response(sample_chat_completion)
        registry.register("openai", StubLLMProvider(openai_stub))
        service = ChatServiceImpl(registry)
        request = ChatCompletionRequest(
            model="openai/gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
        )

        assert await service.complete_chat(request) == ChatCompletionResult.model_validate(
            sample_chat_completion.model_dump()
        )

    @pytest.mark.asyncio
    async def test_complete_chat_with_optional_params(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ) -> None:
        """Test chat completion with optional parameters."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
            temperature=0.7,
            max_tokens=100,
            top_p=0.9,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        result = await chat_service.complete_chat(request)

        assert result == ChatCompletionResult.model_validate(sample_chat_completion.model_dump())
        # Verify that optional params were included in the call
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        assert "temperature" in call_kwargs
        assert "max_tokens" in call_kwargs
        assert "top_p" in call_kwargs

    @pytest.mark.asyncio
    async def test_complete_chat_failure(self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient) -> None:
        """Test chat completion failure."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
        )
        openai_stub.chat.completions.set_side_effect(Exception("API Error"))

        with pytest.raises(AppException) as exc_info:
            await chat_service.complete_chat(request)

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
        assert exc_info.value.message is not None
        assert "Failed to complete chat" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_complete_chat_preserves_system_message_content(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ):
        """Test that system messages are sent to API without modification."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.SYSTEM, text_content="[SYSTEM] You are helpful [/SYSTEM]")],
            stream=False,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        await chat_service.complete_chat(request)

        # Verify that the message was sent without modification
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        messages = call_kwargs["messages"]
        assert len(messages) == 1
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "[SYSTEM] You are helpful [/SYSTEM]"

    @pytest.mark.asyncio
    async def test_complete_chat_preserves_user_message_content(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ):
        """Test that user messages are sent to API without modification."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="<<Hello>>")],
            stream=False,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        await chat_service.complete_chat(request)

        # Verify that the message was sent without modification
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        messages = call_kwargs["messages"]
        assert len(messages) == 1
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "<<Hello>>"

    @pytest.mark.asyncio
    async def test_complete_chat_preserves_assistant_prefix_message(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ):
        """Test that assistant prefix messages are sent to API without modification."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.USER, text_content="Question"),
                ProviderMessage(role=MessageRole.ASSISTANT, text_content="Answer: "),
            ],
            stream=False,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        await chat_service.complete_chat(request)

        # Verify that both messages were sent without modification
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        messages = call_kwargs["messages"]
        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Question"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == "Answer: "

    @pytest.mark.asyncio
    async def test_complete_chat_preserves_multiple_system_messages(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ):
        """Test that multiple system messages are sent to API without modification."""
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.SYSTEM, text_content="System instruction 1"),
                ProviderMessage(role=MessageRole.SYSTEM, text_content="System instruction 2"),
                ProviderMessage(role=MessageRole.USER, text_content="User question"),
            ],
            stream=False,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        await chat_service.complete_chat(request)

        # Verify that all messages were sent without modification
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        messages = call_kwargs["messages"]
        assert len(messages) == 3
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "System instruction 1"
        assert messages[1]["role"] == "system"
        assert messages[1]["content"] == "System instruction 2"
        assert messages[2]["role"] == "user"
        assert messages[2]["content"] == "User question"

    @pytest.mark.asyncio
    async def test_complete_chat_generates_seed_when_none_provided(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ) -> None:
        """Test that a random seed is generated when chat_params.seed is None."""
        from filomesa.domain.value_objects.chat_params import ChatParams

        chat_params = ChatParams(seed=None, temperature=0.7)
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
            chat_params=chat_params,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        await chat_service.complete_chat(request)

        # Verify that seed was generated and added to the API call
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        assert "seed" in call_kwargs
        assert call_kwargs["seed"] is not None
        assert isinstance(call_kwargs["seed"], int)
        assert 0 <= call_kwargs["seed"] < 2**32

        # Verify that the original chat_params was not mutated (value object should be immutable)
        assert request.chat_params is not None
        assert request.chat_params.seed is None

    @pytest.mark.asyncio
    async def test_complete_chat_uses_provided_seed(
        self,
        chat_service: ChatServiceImpl,
        openai_stub: StubOpenAIClient,
        sample_chat_completion: ChatCompletion,
    ) -> None:
        """Test that a provided seed is used without modification."""
        from filomesa.domain.value_objects.chat_params import ChatParams

        expected_seed = 12345
        chat_params = ChatParams(seed=expected_seed, temperature=0.7)
        request = ChatCompletionRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            stream=False,
            chat_params=chat_params,
        )
        openai_stub.chat.completions.set_response(sample_chat_completion)

        await chat_service.complete_chat(request)

        # Verify that the provided seed was used
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        assert "seed" in call_kwargs
        assert call_kwargs["seed"] == expected_seed

        # Verify that chat_params seed remains unchanged
        assert request.chat_params is not None
        assert request.chat_params.seed == expected_seed
