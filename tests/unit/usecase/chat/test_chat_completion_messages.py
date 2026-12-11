"""Message validation tests for ChatCompletionUseCase."""

from typing import Any

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_request import ChatCompletionParameters, ProviderRequestMessage, StreamOptions
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderOptions
from filomesa.usecase.chat.chat_completion import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseRequest,
)
from filomesa.usecase.chat.provider_option_parsing import parse_provider_options
from tests.unit.stubs.domain_services import StubChatService


@pytest.fixture
def use_case(chat_domain_service: Any) -> ChatCompletionUseCase:
    """Create ChatCompletionUseCase instance."""
    return ChatCompletionUseCase(chat_domain_service=chat_domain_service)


class TestChatCompletionMessages:
    """Test message validation and handling."""

    def test_parse_messages_normalizes_none_to_empty_list(self, use_case: ChatCompletionUseCase) -> None:
        """The parser accepts the optional messages value before request validation."""
        assert use_case._parse_messages({"messages": None}) == []

    def test_parse_messages_normalizes_non_list_iterable(self, use_case: ChatCompletionUseCase) -> None:
        """The parser materializes supported message iterables."""
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="tuple item")

        assert use_case._parse_messages({"messages": (message,)}) == [message]

    def test_parse_messages_preserves_value_object(self, use_case: ChatCompletionUseCase) -> None:
        """Already validated messages pass through the parser unchanged."""
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="validated")

        assert use_case._parse_messages({"messages": [message]}) == [message]

    def test_parse_stream_options_preserves_value_object(self, use_case: ChatCompletionUseCase) -> None:
        """Already validated stream options pass through the parser unchanged."""
        options = StreamOptions(include_usage=False)

        assert use_case._parse_stream_options({"stream_options": options}) is options

    def test_parse_provider_options_preserves_value_object(self, use_case: ChatCompletionUseCase) -> None:
        """Already validated provider options pass through the parser unchanged."""
        options = ProviderOptions(allow_fallbacks=False)

        assert parse_provider_options({"provider_options": options}) is options

    @pytest.mark.asyncio
    async def test_chat_completion_none_messages(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Messages=None should produce empty message list."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": None,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        exc = exc_info.value
        assert exc.error_code == ValidationErrorCode.FIELD_REQUIRED
        chat_service_stub.complete_chat_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_chat_completion_with_chat_message_instances(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ):
        """Direct ProviderRequestMessage instances are converted to provider messages."""

        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [ProviderRequestMessage(role=MessageRole.USER, text_content="already validated")],
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        await use_case.execute(request)

        args, _ = chat_service_stub.complete_chat_calls.get_last_call_args()
        chat_request = args[0]
        assert len(chat_request.messages) == 1
        assert isinstance(chat_request.messages[0], ProviderMessage)
        assert chat_request.messages[0].text_content == "already validated"

    @pytest.mark.asyncio
    async def test_chat_completion_invalid_message_dict(self, use_case: ChatCompletionUseCase) -> None:
        """Invalid message dict should raise validation error."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"content": "missing role"}],
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        assert exc_info.value.context["validation_errors"] == {
            "role": [
                {
                    "type": "missing",
                    "message": "Field required",
                    "location": ["role"],
                }
            ]
        }

    @pytest.mark.asyncio
    async def test_chat_completion_unsupported_message_payload(self, use_case: ChatCompletionUseCase) -> None:
        """Unsupported message payload types should raise error."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [12345],
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_chat_completion_invalid_messages_container(self, use_case: ChatCompletionUseCase) -> None:
        """Non-iterable message container should raise error."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": "not-a-list",
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_chat_completion_stop_as_tuple(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Tuple-valued stop parameter should be converted to list."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stop": ("one", "two"),
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        await use_case.execute(request)

        args, _ = chat_service_stub.complete_chat_calls.get_last_call_args()
        chat_request = args[0]
        assert chat_request.stop == ["one", "two"]

    @pytest.mark.asyncio
    async def test_chat_completion_invalid_stop_type(self, use_case: ChatCompletionUseCase) -> None:
        """Unsupported stop parameter type should raise error."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stop": 123,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_chat_completion_stream_options_instance(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """Stream options dataclass should be forwarded without change."""
        from filomesa.domain.value_objects.chat_request import ChatStreamRequest, StreamOptions

        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": True,
            "stream_options": StreamOptions(include_usage=False),
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_stream_chunks(["chunk"])

        result = await use_case.execute(request)

        assert result.is_streaming is True
        args, _ = chat_service_stub.stream_chat_calls.get_last_call_args()
        chat_request = args[0]
        assert isinstance(chat_request, ChatStreamRequest)
        assert chat_request.stream_options is not None
        assert chat_request.stream_options.include_usage is False

    @pytest.mark.asyncio
    async def test_chat_completion_stream_options_dict(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """Stream options dict should be validated and converted."""
        from filomesa.domain.value_objects.chat_request import StreamOptions

        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": True,
            "stream_options": {"include_usage": False},
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_stream_chunks(["chunk"])

        await use_case.execute(request)

        stream_options = chat_service_stub.stream_chat_calls.get_last_call_args()[0][0].stream_options
        assert isinstance(stream_options, StreamOptions)
        assert stream_options.include_usage is False

    @pytest.mark.asyncio
    async def test_chat_completion_invalid_stream_options_payload(self, use_case: ChatCompletionUseCase) -> None:
        """Invalid stream options dict should raise validation error."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": True,
            "stream_options": {"unexpected": True},
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        assert exc_info.value.context["validation_errors"]

    @pytest.mark.asyncio
    async def test_chat_completion_invalid_stream_options_type(self, use_case: ChatCompletionUseCase) -> None:
        """Unsupported stream options type should raise error."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": True,
            "stream_options": ["not", "supported"],
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_chat_completion_rejects_media_messages_without_owner(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Media parts cannot be resolved for provider delivery without an owning user."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "What is in this image?"},
                        {
                            "type": "image_url",
                            "image_url": {"url": "media/user-123/pending/vision/upload-123/upload-123.original.jpg"},
                        },
                    ],
                }
            ],
            "stream": True,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_stream_chunks(["chunk"])

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
