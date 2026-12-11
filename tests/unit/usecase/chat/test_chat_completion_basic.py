"""Basic tests for ChatCompletionUseCase."""

from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_request import ChatCompletionParameters
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, DoneEvent, ProviderChunkEvent
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.chat_completion import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseRequest,
    ChatCompletionUseCaseResponse,
)
from tests.unit.stubs.domain_services import StubChatService


def _make_request(params: dict[str, Any]) -> ChatCompletionUseCaseRequest:
    payload = params.copy()
    model = str(payload.pop("model"))
    return ChatCompletionUseCaseRequest(
        model_identifier=ModelIdentifier.parse(model),
        completion_params=ChatCompletionParameters.model_validate(payload),
    )


@pytest.fixture
def use_case(chat_domain_service: Any) -> ChatCompletionUseCase:
    """Create ChatCompletionUseCase instance."""
    return ChatCompletionUseCase(chat_domain_service=chat_domain_service)


class TestChatCompletionBasic:
    """Test basic chat completion functionality."""

    @pytest.mark.asyncio
    async def test_chat_completion_non_streaming(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion_params: Any,
        sample_completion: Any,
    ):
        """Test non-streaming chat completion."""
        request = _make_request(sample_completion_params)
        chat_service_stub.set_completion_response(sample_completion)

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert isinstance(result, ChatCompletionUseCaseResponse)
        assert result.is_streaming is False
        assert result.completion == sample_completion
        chat_service_stub.complete_chat_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_keeps_original_identifier_when_registry_returns_none(
        self,
        chat_domain_service: Any,
        chat_service_stub: StubChatService,
        sample_completion_params: Any,
        sample_completion: Any,
    ) -> None:
        registry = MagicMock(spec=ProviderRegistryInterface)
        registry.resolve_identifier_async.return_value = None
        registry.resolve_async.return_value = None
        chat_service_stub.set_completion_response(sample_completion)
        use_case = ChatCompletionUseCase(chat_domain_service=chat_domain_service, provider_registry=registry)

        result = await use_case.execute(_make_request(sample_completion_params))

        assert result.completion == sample_completion
        registry.resolve_async.assert_called_once_with(ModelIdentifier.parse("gpt-3.5-turbo"))

    @pytest.mark.asyncio
    async def test_chat_completion_streaming(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_streaming_params: Any,
    ) -> None:
        """Test streaming chat completion."""
        request = _make_request(sample_streaming_params)
        chat_service_stub.set_stream_chunks(["data: chunk1", "data: chunk2", "data: [DONE]"])

        result = await use_case.execute(request)

        assert isinstance(result, ChatCompletionUseCaseResponse)
        assert result.is_streaming is True
        assert isinstance(result.completion, AsyncGenerator)
        chat_service_stub.stream_chat_calls.assert_called_once()

        chunks: list[ChatStreamEvent] = []
        async for chunk in result.completion:
            chunks.append(chunk)
        assert [chunk.choices[0].delta.content for chunk in chunks if isinstance(chunk, ProviderChunkEvent)] == [
            "chunk1",
            "chunk2",
        ]
        assert isinstance(chunks[-1], DoneEvent)

    @pytest.mark.asyncio
    async def test_chat_completion_non_streaming_service_error(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion_params: Any,
    ):
        """Test non-streaming completion with service error."""
        request = _make_request(sample_completion_params)
        service_error = AppException(ServerErrorCode.INTERNAL_ERROR, "Failed to complete chat")
        chat_service_stub.complete_chat_side_effect = service_error

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "Failed to complete chat" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chat_completion_streaming_detection(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """Test streaming detection logic."""
        # Streaming request
        streaming_params: dict[str, Any] = {
            "model": "gpt-3.5-turbo",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": True,
        }
        streaming_request = _make_request(streaming_params)
        chat_service_stub.set_stream_chunks(["data: test"])
        streaming_result = await use_case.execute(streaming_request)
        assert streaming_result.is_streaming is True

        # Non-streaming request
        non_streaming_params: dict[str, Any] = {
            "model": "gpt-3.5-turbo",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
        }
        non_stream_request = _make_request(non_streaming_params)
        mock_completion = ChatCompletionResult(
            id="test-id",
            choices=[],
            created=1677652288,
            model="gpt-3.5-turbo",
            object="chat.completion",
        )
        chat_service_stub.set_completion_response(mock_completion)
        non_stream_result = await use_case.execute(non_stream_request)
        assert non_stream_result.is_streaming is False

    @pytest.mark.asyncio
    async def test_chat_completion_missing_stream_parameter(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """Test completion when stream parameter is missing (defaults to False)."""
        params: dict[str, Any] = {
            "model": "gpt-3.5-turbo",
            "messages": [{"role": "user", "content": "Test"}],
        }
        request = _make_request(params)
        mock_completion = ChatCompletionResult(
            id="test-id",
            choices=[],
            created=1677652288,
            model="gpt-3.5-turbo",
            object="chat.completion",
        )
        chat_service_stub.set_completion_response(mock_completion)

        result = await use_case.execute(request)

        assert result.is_streaming is False
        chat_service_stub.complete_chat_calls.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_request_validation(self, use_case: ChatCompletionUseCase) -> None:
        """Test UseCase request validation."""
        valid_params: dict[str, Any] = {
            "model": "gpt-3.5-turbo",
            "messages": [{"role": "user", "content": "Valid request"}],
        }
        model_value = valid_params.pop("model")
        valid_request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(model_value),
            completion_params=ChatCompletionParameters.model_validate(valid_params),
        )

        assert isinstance(valid_request, ChatCompletionUseCaseRequest)
        assert valid_request.model_identifier.to_wire_value() == "gpt-3.5-turbo"
        assert "model" not in (valid_request.completion_params.model_extra or {})
        assert valid_request.completion_params.messages is not None

    @pytest.mark.asyncio
    async def test_chat_completion_use_case_type_safety(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion_params: Any,
        sample_completion: Any,
    ):
        """Test UseCase maintains proper type safety."""
        request = _make_request(sample_completion_params)
        chat_service_stub.set_completion_response(sample_completion)

        result = await use_case.execute(request)

        assert isinstance(result, ChatCompletionUseCaseResponse)
        assert isinstance(result.is_streaming, bool)
        assert isinstance(result.completion, ChatCompletionResult)

    @pytest.mark.asyncio
    async def test_chat_completion_streaming_with_usage_included(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_streaming_params: Any,
    ):
        """Test streaming chat completion includes stream_options with include_usage=True."""
        from filomesa.domain.value_objects.chat_request import ChatStreamRequest

        request = _make_request(sample_streaming_params)
        chat_service_stub.set_stream_chunks(["data: chunk1", "data: [DONE]"])

        result = await use_case.execute(request)

        assert result.is_streaming is True

        args, _ = chat_service_stub.stream_chat_calls.get_last_call_args()
        chat_request = args[0]
        assert isinstance(chat_request, ChatStreamRequest)
        assert chat_request.stream_options is not None
        assert chat_request.stream_options.include_usage is True

    @pytest.mark.asyncio
    async def test_chat_completion_domain_service_value_error(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion_params: Any,
    ):
        """ValueError from domain service should be converted to AppException."""
        chat_service_stub.complete_chat_side_effect = ValueError("boom")
        request = _make_request(sample_completion_params)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "boom" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chat_completion_with_chat_prompt_config(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """chat_prompt_config should be extracted from params for non-streaming requests."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "chat_prompt_config": {
                "history_message_count": 10,
                "manual_prompt_template": {
                    "before_user": "[USER]",
                    "after_user": "[/USER]",
                },
            },
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result = await use_case.execute(request)

        assert result.is_streaming is False
        args, _ = chat_service_stub.complete_chat_calls.get_last_call_args()
        chat_request = args[0]
        assert "chat_prompt_config" not in chat_request.options
