"""Tests for Chat Service Streaming Operations."""

import json

import pytest
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.stubs.openai import StubAsyncStream, StubLLMProvider, StubOpenAIClient


class TestChatServiceStreaming:
    """Test cases for ChatServiceImpl streaming operations."""

    @pytest.mark.asyncio
    async def test_stream_chat_success(self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient) -> None:
        """Test streaming chat completion successfully."""

        chunk_sequence = [
            ChatCompletionChunk(
                id="chatcmpl-123",
                object="chat.completion.chunk",
                created=1234567890,
                model="gpt-4",
                choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hello"), finish_reason=None)],
            ),
            ChatCompletionChunk(
                id="chatcmpl-123",
                object="chat.completion.chunk",
                created=1234567890,
                model="gpt-4",
                choices=[ChunkChoice(index=0, delta=ChoiceDelta(content=" World"), finish_reason=None)],
            ),
            ChatCompletionChunk(
                id="chatcmpl-123",
                object="chat.completion.chunk",
                created=1234567890,
                model="gpt-4",
                choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="!"), finish_reason="stop")],
            ),
        ]

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
        )
        openai_stub.chat.completions.set_response(StubAsyncStream(chunk_sequence))

        result = chat_service.stream_chat(request)

        chunks: list[str] = []
        async for chunk in result:
            chunks.append(serialize_chat_stream_event(chunk))

        # Should have 1 early metadata + 3 content chunks + 1 final metadata chunk + [DONE] message
        assert len(chunks) == 6
        assert chunks[-1] == "data: [DONE]\n\n"

        # Check that all chunks are in SSE format
        for chunk in chunks[:-1]:
            assert chunk.startswith("data: ")
            assert chunk.endswith("\n\n")

        # Verify metadata chunks are present (early + final)
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) == 2

    @pytest.mark.asyncio
    async def test_stream_chat_rejects_request_options_for_unsupported_provider(
        self, chat_service: ChatServiceImpl
    ) -> None:
        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            provider_request_options=ProviderRequestOptions.model_validate(
                {"chat_template_kwargs": {"target_lang": "en"}}
            ),
        )

        with pytest.raises(AppException) as error:
            async for _ in chat_service.stream_chat(request):
                pass

        assert error.value.error_code == ProviderErrorCode.REQUEST_OPTIONS_INVALID

    @pytest.mark.asyncio
    async def test_stream_chat_dispatches_request_options_to_capable_provider(
        self, openai_stub: StubOpenAIClient
    ) -> None:
        class CapableProvider(StubLLMProvider):
            supports_provider_request_options = True

            def __init__(self, client: StubOpenAIClient) -> None:
                super().__init__(client)
                self.received_options: ProviderRequestOptions | None = None

            def stream_chat_with_request_options(
                self,
                messages: list[ProviderMessage],
                model: str,
                params: ChatParams,
                model_reference: str | None,
                provider_request_options: ProviderRequestOptions,
            ):
                del messages, model, params, model_reference
                self.received_options = provider_request_options
                raise RuntimeError("request options dispatch reached")

        provider = CapableProvider(openai_stub)
        service = ChatServiceImpl(provider)
        options = ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "en"}})
        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            provider_request_options=options,
        )

        with pytest.raises(RuntimeError, match="request options dispatch reached"):
            async for _ in service.stream_chat(request):
                pass

        assert provider.received_options is options

    @pytest.mark.asyncio
    async def test_stream_chat_with_error(self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient) -> None:
        """Test streaming chat completion with error."""
        from filomesa.domain.value_objects.streaming_error import StreamingErrorData

        stream_sequence: list[ChatCompletionChunk | Exception] = [
            ChatCompletionChunk(
                id="chatcmpl-123",
                object="chat.completion.chunk",
                created=1234567890,
                model="gpt-4",
                choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hello"), finish_reason=None)],
            ),
            Exception("Streaming error"),
        ]

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
        )
        stream_sequence_typed: list[ChatCompletionChunk | Exception] = stream_sequence
        openai_stub.chat.completions.set_response(StubAsyncStream(stream_sequence_typed))

        result = chat_service.stream_chat(request)

        chunks: list[str] = []
        async for chunk in result:
            chunks.append(serialize_chat_stream_event(chunk))

        # Should have 1 early metadata + 1 successful chunk + error message + [DONE]
        assert len(chunks) == 4
        assert chunks[-1] == "data: [DONE]\n\n"
        # Verify error chunk contains valid JSON and validate with Pydantic
        assert "error" in chunks[-2]
        # Extract JSON from SSE format (remove "data: " prefix and "\n\n" suffix)
        error_json_str = chunks[-2].replace("data: ", "").replace("\n\n", "")
        # Validate using Pydantic model
        error_data = StreamingErrorData.model_validate_json(error_json_str)
        assert error_data.error.detail == "Streaming error"
        assert error_data.error.type == "streaming_error"
        assert error_data.error.error_code == "error.server.internalError"

    @pytest.mark.asyncio
    async def test_stream_chat_ensures_stream_true(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that stream_chat ensures stream=True in request."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Test"), finish_reason="stop")],
                )
            ]
        )

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)

        async for _ in result:
            pass

        # Verify that stream was set to True in the API call
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        assert call_kwargs["stream"] is True
        assert call_kwargs["stream_options"]["include_usage"] is True

    @pytest.mark.asyncio
    async def test_stream_chat_preserves_wrapped_messages(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that wrapped messages are sent to API without modification in streaming mode."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Response"), finish_reason="stop")],
                )
            ]
        )

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.SYSTEM, text_content="[SYSTEM]Instructions[/SYSTEM]"),
                ProviderMessage(role=MessageRole.USER, text_content="<<Question>>"),
            ],
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)

        async for _ in result:
            pass

        # Verify that messages were sent without modification
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        messages = call_kwargs["messages"]
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "[SYSTEM]Instructions[/SYSTEM]"
        assert messages[1]["role"] == "user"
        assert messages[1]["content"] == "<<Question>>"

    @pytest.mark.asyncio
    async def test_stream_chat_with_assistant_prefix_includes_prefix_length(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that streaming chat includes prefix_length when assistant prefix is present."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Response"), finish_reason="stop")],
                )
            ]
        )

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.USER, text_content="Question"),
                ProviderMessage(role=MessageRole.ASSISTANT, text_content="Answer: "),
            ],
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)

        chunks: list[str] = []
        async for chunk in result:
            chunks.append(serialize_chat_stream_event(chunk))

        # Find metadata chunks
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) >= 1

        # Check that prefix_length is included in metadata and equals length of "Answer: "
        for metadata_chunk in metadata_chunks:
            metadata_json = json.loads(metadata_chunk.replace("data: ", "").strip())
            generation_request = metadata_json["generation_request"]
            assert generation_request["prefix_length"] == 8  # len("Answer: ")

    @pytest.mark.asyncio
    async def test_stream_chat_without_assistant_prefix_no_prefix_length(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that streaming chat does not include prefix_length when no assistant prefix is present."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Response"), finish_reason="stop")],
                )
            ]
        )

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.USER, text_content="Question"),
            ],
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)

        chunks: list[str] = []
        async for chunk in result:
            chunks.append(serialize_chat_stream_event(chunk))

        # Find metadata chunks
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) >= 1

        # Check that prefix_length is not included in metadata when no assistant prefix
        for metadata_chunk in metadata_chunks:
            metadata_json = json.loads(metadata_chunk.replace("data: ", "").strip())
            assert "prefix_length" not in metadata_json["generation_request"]

    @pytest.mark.asyncio
    async def test_stream_chat_with_japanese_prefix_calculates_correct_length(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that prefix_length correctly handles multi-byte characters like Japanese."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Response"), finish_reason="stop")],
                )
            ]
        )

        request = ChatStreamRequest(
            model="gpt-4",
            messages=[
                ProviderMessage(role=MessageRole.USER, text_content="Question"),
                ProviderMessage(role=MessageRole.ASSISTANT, text_content="答えは"),  # character: ignore
            ],
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)

        chunks: list[str] = []
        async for chunk in result:
            chunks.append(serialize_chat_stream_event(chunk))

        # Find metadata chunks
        metadata_chunks = [c for c in chunks if '"type": "metadata"' in c]
        assert len(metadata_chunks) >= 1

        # Check that prefix_length equals 3
        for metadata_chunk in metadata_chunks:
            metadata_json = json.loads(metadata_chunk.replace("data: ", "").strip())
            generation_request = metadata_json["generation_request"]
            assert generation_request["prefix_length"] == 3

    @pytest.mark.asyncio
    async def test_stream_chat_generates_seed_when_none_provided(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that streaming chat generates random seed when chat_params.seed is None."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hello"), finish_reason="stop")],
                )
            ]
        )

        chat_params = ChatParams(seed=None, temperature=0.7)
        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            chat_params=chat_params,
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)
        async for _ in result:
            pass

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
    async def test_stream_chat_uses_provided_seed(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test that streaming chat uses provided seed without modification."""

        stream = StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chatcmpl-123",
                    object="chat.completion.chunk",
                    created=1234567890,
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="Hello"), finish_reason="stop")],
                )
            ]
        )

        expected_seed = 54321
        chat_params = ChatParams(seed=expected_seed, temperature=0.7)
        request = ChatStreamRequest(
            model="gpt-4",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Hello")],
            chat_params=chat_params,
        )
        openai_stub.chat.completions.set_response(stream)

        result = chat_service.stream_chat(request)
        async for _ in result:
            pass

        # Verify that the provided seed was used
        _, call_kwargs = openai_stub.chat.completions.create_calls.get_last_call_args()
        assert "seed" in call_kwargs
        assert call_kwargs["seed"] == expected_seed

        # Verify that chat_params seed remains unchanged
        assert request.chat_params is not None
        assert request.chat_params.seed == expected_seed
