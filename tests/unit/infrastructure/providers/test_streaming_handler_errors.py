"""StreamingChatHandler error-path tests."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import MagicMock

import pytest
from openai import APIConnectionError, APIError, APITimeoutError, BadRequestError, RateLimitError
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta

from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import (
    build_api_payload,
    decode_sse_json,
)
from tests.unit.stubs.openai import StubAsyncStream


class TestStreamingChatHandlerErrors:
    """Error handling tests for StreamingChatHandler."""

    @pytest.fixture
    def sample_request(self) -> ChatStreamRequest:
        return ChatStreamRequest(
            model="gpt-error",
            messages=[ProviderMessage(role=MessageRole.USER, text_content="test")],
        )

    @pytest.fixture
    def sample_payload(self, sample_request: ChatStreamRequest) -> dict[str, Any]:
        return build_api_payload(sample_request)

    @pytest.fixture
    def mock_response(self) -> MagicMock:
        response = MagicMock()
        response.request = MagicMock()
        return response

    @pytest.fixture
    def mock_request(self) -> MagicMock:
        return MagicMock()

    @staticmethod
    def _connection_error() -> APIConnectionError:
        return APIConnectionError(request=MagicMock())

    @staticmethod
    def _chunk() -> ChatCompletionChunk:
        return ChatCompletionChunk(
            id="chunk-1",
            object="chat.completion.chunk",
            created=0,
            model="gpt-error",
            choices=[ChunkChoice(index=0, delta=ChoiceDelta(content="hello"))],
        )

    @pytest.mark.asyncio
    async def test_stream_chat_rejects_non_stream_response_shape(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        mock_openai_client.chat.completions.create.return_value = ChatCompletion(
            id="chatcmpl-test",
            object="chat.completion",
            created=0,
            model="gpt-error",
            choices=[],
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        assert len(chunks) == 2
        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == ServerErrorCode.INTERNAL_ERROR.value
        assert error_data["error"]["detail"] == "OpenAI streaming endpoint returned a non-stream response"
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_rate_limit_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_response: MagicMock,
    ) -> None:
        mock_response.status_code = 429
        mock_openai_client.chat.completions.create.side_effect = RateLimitError(
            "Rate limit exceeded", response=mock_response, body=None
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        assert chunks[-1] == "data: [DONE]\n\n"
        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiRateLimit"
        assert error_data["error"]["type"] == "rate_limit_error"
        assert "Rate limit exceeded" in error_data["error"]["detail"]
        assert error_data["error"]["context"]["status_code"] == 429

    @pytest.mark.asyncio
    async def test_stream_chat_app_exception_rate_limit_uses_rate_limit_sse_type(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream(
            [AppException(ExternalApiErrorCode.OPENAI_RATE_LIMIT, "provider rate limit")]
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == ExternalApiErrorCode.OPENAI_RATE_LIMIT.value
        assert error_data["error"]["type"] == "rate_limit_error"
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_timeout_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_request: MagicMock,
    ) -> None:
        mock_openai_client.chat.completions.create.side_effect = APITimeoutError(request=mock_request)

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        assert chunks[-1] == "data: [DONE]\n\n"
        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiTimeout"
        assert error_data["error"]["type"] == "timeout_error"

    @pytest.mark.asyncio
    async def test_stream_chat_connection_error_before_stream_maps_to_model_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        mock_openai_client.chat.completions.create.side_effect = self._connection_error()

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == ChatErrorCode.MODEL_UNAVAILABLE.value
        assert error_data["error"]["type"] == "model_error"
        assert chunks[-1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("failure_position", ["before_first_chunk", "after_chunk"])
    async def test_stream_chat_connection_error_during_stream_maps_to_model_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        failure_position: str,
    ) -> None:
        sequence = (
            [self._connection_error()]
            if failure_position == "before_first_chunk"
            else [self._chunk(), self._connection_error()]
        )
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream(sequence)

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = next(decode_sse_json(chunk) for chunk in chunks if '"error_code"' in chunk)
        assert error_data["error"]["error_code"] == ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED.value
        assert error_data["error"]["type"] == "api_error"
        assert error_data["error"]["context"] == {
            "phase": "provider_disconnect",
            "chunk_count": 1 if failure_position == "after_chunk" else 0,
        }
        assert chunks[-1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "failure",
        [
            pytest.param(APITimeoutError(request=MagicMock()), id="timeout"),
            pytest.param(APIError("api failure", request=MagicMock(), body=None), id="api-error"),
            pytest.param(RuntimeError("iterator failure"), id="unknown"),
        ],
    )
    async def test_stream_chat_iterator_failures_keep_non_connection_classification(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        failure: Exception,
    ) -> None:
        mock_openai_client.chat.completions.create.return_value = StubAsyncStream([failure])

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error = next(decode_sse_json(chunk)["error"] for chunk in chunks if '"error_code"' in chunk)
        if isinstance(failure, APITimeoutError):
            expected_code = ExternalApiErrorCode.OPENAI_TIMEOUT.value
        elif isinstance(failure, APIError):
            expected_code = ExternalApiErrorCode.OPENAI_ERROR.value
        else:
            expected_code = ServerErrorCode.INTERNAL_ERROR.value
        assert error["error_code"] == expected_code
        assert chunks[-1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_cancellation_propagates_without_error_frame_or_done(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        class CancelledStream:
            async def __anext__(self) -> object:
                raise asyncio.CancelledError

        mock_openai_client.chat.completions.create.return_value = CancelledStream()
        stream = streaming_handler.stream_chat(sample_request, sample_payload)

        with pytest.raises(asyncio.CancelledError):
            await stream.__anext__()

        with pytest.raises(StopAsyncIteration):
            await stream.__anext__()

    @pytest.mark.asyncio
    async def test_stream_chat_bad_request_with_model_word_is_generic_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_response: MagicMock,
    ) -> None:
        mock_response.status_code = 400
        mock_openai_client.chat.completions.create.side_effect = BadRequestError(
            "The model 'gpt-error' does not exist", response=mock_response, body=None
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiError"
        assert error_data["error"]["type"] == "api_error"
        assert error_data["error"]["detail"] == "The model 'gpt-error' does not exist"
        assert error_data["error"]["context"]["status_code"] == 400

    @pytest.mark.asyncio
    async def test_stream_chat_bad_request_api_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_response: MagicMock,
    ) -> None:
        mock_openai_client.chat.completions.create.side_effect = BadRequestError(
            "Invalid parameter temperature",
            response=mock_response,
            body=None,
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiError"
        assert error_data["error"]["type"] == "api_error"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "body",
        [
            {"type": "exceed_context_size_error", "message": "prompt too long"},
            {"code": "context_length_exceeded", "message": "context overflow"},
            {"type": "BadRequestError", "code": 400, "message": "maximum context length exceeded"},
        ],
    )
    async def test_stream_chat_context_size_error_uses_shared_sse_contract(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_response: MagicMock,
        body: dict[str, object],
    ) -> None:
        mock_response.status_code = 400
        mock_openai_client.chat.completions.create.side_effect = BadRequestError(
            str(body["message"]), response=mock_response, body=body
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error = decode_sse_json(chunks[0])["error"]
        assert error["error_code"] == ChatErrorCode.CONTEXT_SIZE_EXCEEDED.value
        assert error["detail"] == body["message"]
        assert error["type"] == "context_size_error"

    @pytest.mark.asyncio
    async def test_stream_chat_llama_cpp_context_size_error_exposes_numbers_in_sse_context(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_response: MagicMock,
    ) -> None:
        mock_response.status_code = 400
        body = {
            "error": {
                "code": 400,
                "message": "prompt too long",
                "type": "exceed_context_size_error",
                "n_prompt_tokens": 5120,
                "n_ctx": 4096,
                "request_body": "must not leak",
            }
        }
        mock_openai_client.chat.completions.create.side_effect = BadRequestError(
            "prompt too long", response=mock_response, body=body
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error = decode_sse_json(chunks[0])["error"]
        assert error["error_code"] == ChatErrorCode.CONTEXT_SIZE_EXCEEDED.value
        assert error["context"] == {
            "status_code": 400,
            "error_type": "exceed_context_size_error",
            "prompt_length": 5120,
            "context_limit": 4096,
        }
        assert error["category"] == "chat"
        assert error["workflow_error_policy"] is None

    @pytest.mark.asyncio
    async def test_stream_chat_known_image_rejection_uses_safe_validation_sse_contract(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        mock_response: MagicMock,
    ) -> None:
        mock_response.status_code = 400
        image_payload = {
            "model": sample_request.model,
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,fixture"}}],
                }
            ],
        }
        mock_openai_client.chat.completions.create.side_effect = BadRequestError(
            "provider fallback",
            response=mock_response,
            body={
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
                "status": 400,
            },
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, image_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        error = error_data["error"]
        assert error["error_code"] == "error.validation.fieldInvalid"
        assert error["type"] == "validation_error"
        assert error["detail"] == "This model or current settings do not accept image inputs."
        assert error["context"] is None
        assert "provider" not in json.dumps(error_data).lower()
        assert "image input is not supported by this model" not in json.dumps(error_data)
        assert chunks[1] == "data: [DONE]\n\n"

    @pytest.mark.asyncio
    async def test_stream_chat_api_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
        mock_request: MagicMock,
    ) -> None:
        mock_openai_client.chat.completions.create.side_effect = APIError(
            "Service unavailable",
            request=mock_request,
            body=None,
        )

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.externalApi.openaiError"
        assert error_data["error"]["type"] == "api_error"

    @pytest.mark.asyncio
    async def test_stream_chat_unknown_error(
        self,
        streaming_handler: StreamingChatHandler,
        mock_openai_client: MagicMock,
        sample_request: ChatStreamRequest,
        sample_payload: dict[str, Any],
    ) -> None:
        mock_openai_client.chat.completions.create.side_effect = RuntimeError("boom")

        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

        error_data = decode_sse_json(chunks[0])
        assert error_data["error"]["error_code"] == "error.server.internalError"
        assert error_data["error"]["type"] == "streaming_error"
        assert error_data["error"]["detail"] == "Failed to stream chat"
