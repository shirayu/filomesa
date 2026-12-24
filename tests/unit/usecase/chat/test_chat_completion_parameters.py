"""Parameter handling tests for ChatCompletionUseCase."""

from typing import Any

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_request import ChatCompletionParameters
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_options import ProviderOptions
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort
from filomesa.usecase.chat.chat_completion import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseRequest,
    ChatCompletionUseCaseResponse,
)
from tests.unit.stubs.domain_services import StubChatService


@pytest.fixture
def use_case(chat_domain_service: Any) -> ChatCompletionUseCase:
    """Create ChatCompletionUseCase instance."""
    return ChatCompletionUseCase(chat_domain_service=chat_domain_service)


class TestChatCompletionParameters:
    """Test parameter extraction and handling."""

    def test_reasoning_effort_is_typed_at_the_direct_completion_boundary(self) -> None:
        params = ChatCompletionParameters.model_validate({"reasoning_effort": "high"})

        assert params.reasoning_effort == ReasoningEffort.HIGH

    @pytest.mark.asyncio
    async def test_json_schema_is_owned_by_chat_params_at_the_sessionless_stream_boundary(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "response",
                "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}},
            },
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters.model_validate(
                {
                    "messages": [{"role": "user", "content": "Return the object"}],
                    "stream": True,
                    "response_format": response_format,
                }
            ),
        )
        chat_service_stub.set_stream_chunks(["data: chunk1"])

        await use_case.execute(request)

        chat_request: Any = chat_service_stub.stream_chat_calls.get_last_call_args()[0][0]
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.response_format == response_format
        assert "response_format" not in chat_request.options

    @pytest.mark.asyncio
    async def test_schema_less_json_schema_is_rejected_at_the_sessionless_boundary(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters.model_validate(
                {
                    "messages": [{"role": "user", "content": "Return JSON"}],
                    "stream": True,
                    "response_format": {"type": "json_schema", "json_schema": {"name": "response"}},
                }
            ),
        )

        with pytest.raises(AppException) as error:
            await use_case.execute(request)

        assert error.value.error_code == ValidationErrorCode.FIELD_INVALID
        chat_service_stub.stream_chat_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_malformed_schema_is_rejected_before_sessionless_provider_call(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse("gpt-4"),
            completion_params=ChatCompletionParameters.model_validate(
                {
                    "messages": [{"role": "user", "content": "Return JSON"}],
                    "stream": True,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {"name": "response", "schema": {"type": "json_schema"}},
                    },
                }
            ),
        )

        with pytest.raises(AppException) as error:
            await use_case.execute(request)

        assert error.value.error_code == ValidationErrorCode.FIELD_INVALID
        chat_service_stub.stream_chat_calls.assert_not_called()

    @pytest.mark.parametrize("invalid_top_k", [-1])
    def test_negative_top_k_is_rejected_at_the_direct_completion_boundary(self, invalid_top_k: int) -> None:
        with pytest.raises(ValueError):
            ChatCompletionParameters.model_validate({"top_k": invalid_top_k})

    @pytest.mark.parametrize("invalid_penalty", [0.0, -1.0, float("inf"), float("nan")])
    def test_invalid_repetition_penalty_is_rejected(self, invalid_penalty: float) -> None:
        with pytest.raises(ValueError):
            ChatCompletionParameters.model_validate({"repetition_penalty": invalid_penalty})

    def test_invalid_reasoning_effort_is_rejected_at_the_direct_completion_boundary(self) -> None:
        with pytest.raises(ValueError):
            ChatCompletionParameters.model_validate({"reasoning_effort": "not-a-level"})

    @pytest.mark.asyncio
    async def test_chat_completion_with_invalid_provider_options(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """Invalid provider_options payload type should raise AppException."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "provider_options": "not-a-dict",
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        chat_service_stub.complete_chat_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_chat_completion_with_provider_options_instance(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """ProviderOptions instance should be accepted directly."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "provider_options": ProviderOptions(allow_fallbacks=False),
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result = await use_case.execute(request)

        assert result.is_streaming is False

    @pytest.mark.asyncio
    async def test_chat_completion_with_invalid_provider_options_dict(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """Invalid provider_options dict should raise AppException."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "provider_options": {"allow_fallbacks": "nope"},
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        assert exc_info.value.context["validation_errors"]
        chat_service_stub.complete_chat_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_chat_completion_with_max_completion_tokens(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """max_completion_tokens parameter should be extracted and recorded in ChatParams."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "max_completion_tokens": 500,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert result.is_streaming is False
        chat_request: Any = chat_service_stub.complete_chat_calls.get_last_call_args()[0][0]
        assert chat_request.max_tokens == 500
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.max_completion_tokens == 500

    @pytest.mark.asyncio
    async def test_chat_completion_with_legacy_max_tokens(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Legacy max_tokens parameter should be extracted and recorded."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "max_tokens": 300,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert result.is_streaming is False
        chat_request: Any = chat_service_stub.complete_chat_calls.get_last_call_args()[0][0]
        assert chat_request.max_tokens == 300
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.max_tokens == 300

    @pytest.mark.asyncio
    async def test_chat_completion_max_completion_tokens_takes_precedence(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """When both parameters are provided, max_completion_tokens should take precedence."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "max_completion_tokens": 500,
            "max_tokens": 300,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert result.is_streaming is False
        chat_request: Any = chat_service_stub.complete_chat_calls.get_last_call_args()[0][0]
        assert chat_request.max_tokens == 500
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.max_completion_tokens == 500

    @pytest.mark.asyncio
    async def test_chat_completion_streaming_with_max_completion_tokens(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
    ) -> None:
        """max_completion_tokens should work correctly with streaming requests."""

        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": True,
            "max_completion_tokens": 1000,
            "temperature": 0.7,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_stream_chunks(["data: chunk1"])

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert result.is_streaming is True
        chat_request: Any = chat_service_stub.stream_chat_calls.get_last_call_args()[0][0]
        assert chat_request.max_tokens == 1000
        assert chat_request.temperature == 0.7
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.max_completion_tokens == 1000
        assert chat_request.chat_params.temperature == 0.7

    @pytest.mark.asyncio
    async def test_chat_completion_with_seed_parameter(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """seed parameter should be extracted and recorded in ChatParams."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "seed": 12345,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert result.is_streaming is False
        chat_request: Any = chat_service_stub.complete_chat_calls.get_last_call_args()[0][0]
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.seed == 12345
        assert "seed" not in chat_request.options

    @pytest.mark.asyncio
    async def test_chat_completion_with_multiple_parameters(
        self,
        use_case: ChatCompletionUseCase,
        chat_service_stub: StubChatService,
        sample_completion: Any,
    ) -> None:
        """Multiple parameters should all be extracted correctly."""
        params: dict[str, Any] = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Test"}],
            "stream": False,
            "temperature": 0.8,
            "max_completion_tokens": 500,
            "top_p": 0.9,
            "top_k": 0,
            "repetition_penalty": 1.05,
            "frequency_penalty": 0.5,
            "presence_penalty": 0.6,
            "seed": 99999,
        }
        request = ChatCompletionUseCaseRequest(
            model_identifier=ModelIdentifier.parse(str(params.pop("model"))),
            completion_params=ChatCompletionParameters.model_validate(params),
        )
        chat_service_stub.set_completion_response(sample_completion)

        result: ChatCompletionUseCaseResponse = await use_case.execute(request)

        assert result.is_streaming is False
        chat_request: Any = chat_service_stub.complete_chat_calls.get_last_call_args()[0][0]
        assert chat_request.temperature == 0.8
        assert chat_request.max_tokens == 500
        assert chat_request.top_p == 0.9
        assert chat_request.top_k == 0
        assert chat_request.repetition_penalty == 1.05
        assert chat_request.frequency_penalty == 0.5
        assert chat_request.presence_penalty == 0.6
        assert chat_request.chat_params is not None
        assert chat_request.chat_params.temperature == 0.8
        assert chat_request.chat_params.max_completion_tokens == 500
        assert chat_request.chat_params.top_p == 0.9
        assert chat_request.chat_params.top_k == 0
        assert chat_request.chat_params.repetition_penalty == 1.05
        assert chat_request.chat_params.frequency_penalty == 0.5
        assert chat_request.chat_params.presence_penalty == 0.6
        assert chat_request.chat_params.seed == 99999
        assert "repetition_penalty" not in chat_request.options
