"""Stub implementations for OpenAI Async client used in tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from typing import Any

from openai import APIError, APITimeoutError, BadRequestError, RateLimitError
from openai.types import Model
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.response import ErrorResponseData
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import ProviderModelId, WireModelId
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_model import ProviderModel
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.helpers import CallTracker

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


def _msg_to_wire(msg: ProviderMessage) -> dict[str, Any]:
    """Serialize ProviderMessage to OpenAI wire format (content key)."""
    return {"role": msg.role, "content": msg.text_content}


def _stream_error_payload(error_code: ErrorCode, detail: str, error_type: str) -> dict[str, Any]:
    error = ErrorResponseData.from_exception(AppException(error_code, detail)).to_dict()
    error["type"] = error_type
    return {"error": error}


class StubAsyncStream(AsyncIterator[ChatCompletionChunk]):
    """Async iterator stub that yields chat completion chunks."""

    def __init__(self, sequence: Sequence[ChatCompletionChunk | Exception]) -> None:
        self._sequence = list(sequence)
        self._index = 0

    def __aiter__(self) -> StubAsyncStream:
        return self

    async def __anext__(self) -> ChatCompletionChunk:
        if self._index >= len(self._sequence):
            raise StopAsyncIteration

        item = self._sequence[self._index]
        self._index += 1

        if isinstance(item, Exception):
            raise item
        return item


class StalledAsyncStream(AsyncIterator[ChatCompletionChunk]):
    """Async iterator that yields a fixed prefix then hangs forever on the next read.

    Used to simulate a stalled upstream stream where the connection is alive but
    no more data arrives — the classic scenario that requires per-read timeouts.
    """

    def __init__(self, prefix: Sequence[ChatCompletionChunk] = ()) -> None:
        self._prefix = list(prefix)
        self._index = 0
        self.closed = False
        self.close_started = asyncio.Event()
        self.close_released = asyncio.Event()
        self.delay_close = False

    def __aiter__(self) -> StalledAsyncStream:
        return self

    async def __anext__(self) -> ChatCompletionChunk:
        if self._index < len(self._prefix):
            item = self._prefix[self._index]
            self._index += 1
            return item
        # Hang forever — simulates a stalled stream with no StopAsyncIteration or error
        await asyncio.get_event_loop().create_future()
        raise AssertionError("unreachable")  # pragma: no cover

    async def close(self) -> None:
        self.close_started.set()
        if self.delay_close:
            await self.close_released.wait()
        self.closed = True


class _ModelListResponse(BaseModel):
    """Pydantic response model for models.list stub."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    data: list[ProviderModel]


class StubOpenAIChatCompletions:
    """Stub for openai.chat.completions."""

    def __init__(self) -> None:
        self.create_calls = CallTracker()
        self._response: ChatCompletion | StubAsyncStream | None = None
        self._side_effect: Exception | None = None

    def set_response(self, response: ChatCompletion | StubAsyncStream) -> None:
        """Configure the response returned by create()."""
        self._response = response
        self._side_effect = None

    def set_side_effect(self, error: Exception) -> None:
        """Configure create() to raise the provided error."""
        self._side_effect = error

    async def create(self, **kwargs: Any) -> ChatCompletion | StubAsyncStream:
        """Record call and return the configured response."""
        self.create_calls.record(**kwargs)
        if self._side_effect is not None:
            raise self._side_effect
        if self._response is None:
            raise AssertionError("StubOpenAIChatCompletions response is not configured")
        return self._response


class StubOpenAIModelsAPI:
    """Stub for openai.models API."""

    def __init__(self) -> None:
        self.list_calls = CallTracker()
        self._models: list[ProviderModel] = []
        self._side_effect: Exception | None = None

    def set_response(self, models: list[Model | ProviderModel]) -> None:
        self._models = [ProviderModel.model_validate(model.model_dump()) for model in models]
        self._side_effect = None

    def set_side_effect(self, error: Exception) -> None:
        self._side_effect = error

    async def list(self) -> _ModelListResponse:
        self.list_calls.record()
        if self._side_effect is not None:
            raise self._side_effect
        return _ModelListResponse(data=list(self._models))


class StubOpenAIChatAPI:
    """Container for chat APIs."""

    def __init__(self) -> None:
        self.completions = StubOpenAIChatCompletions()


class StubOpenAIClient:
    """Top-level OpenAI client stub with chat/models APIs."""

    def __init__(self) -> None:
        self.chat = StubOpenAIChatAPI()
        self.models = StubOpenAIModelsAPI()


class StubLLMProvider:
    """Stub LLM provider that wraps StubOpenAIClient for testing ChatServiceImpl."""

    def __init__(self, openai_client: StubOpenAIClient) -> None:
        """Initialize with a stub OpenAI client."""
        self._client = openai_client

    async def get_available_models(self) -> list[ProviderModel]:
        """Get available models from stub."""
        from filomesa.domain.errors.codes import ExternalApiErrorCode, ServerErrorCode
        from filomesa.domain.errors.exceptions import AppException

        try:
            response = await self._client.models.list()
            return [ProviderModel.model_validate(model.model_dump()) for model in response.data]
        except RateLimitError as e:
            raise AppException(ExternalApiErrorCode.OPENAI_RATE_LIMIT, str(e)) from e
        except APITimeoutError as e:
            raise AppException(ExternalApiErrorCode.OPENAI_TIMEOUT, str(e)) from e
        except APIError as e:
            raise AppException(ExternalApiErrorCode.OPENAI_ERROR, str(e)) from e
        except Exception as e:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Failed to list models") from e

    async def complete_chat(self, request: Any) -> ChatCompletionResult:
        """Complete chat using stub."""
        import random

        from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode, ServerErrorCode
        from filomesa.domain.errors.exceptions import AppException
        from filomesa.domain.value_objects.chat_request import ChatCompletionRequest

        if not isinstance(request, ChatCompletionRequest):
            raise TypeError(f"Expected ChatCompletionRequest, got {type(request)}")

        try:
            # Build kwargs with only non-None values
            kwargs: dict[str, Any] = {
                "model": request.model,
                "messages": [_msg_to_wire(msg) for msg in request.messages],
                "stream": False,
            }

            # Add optional parameters if they exist
            if hasattr(request, "temperature") and request.temperature is not None:
                kwargs["temperature"] = request.temperature
            if hasattr(request, "max_tokens") and request.max_tokens is not None:
                kwargs["max_tokens"] = request.max_tokens
            if hasattr(request, "top_p") and request.top_p is not None:
                kwargs["top_p"] = request.top_p
            if hasattr(request, "frequency_penalty") and request.frequency_penalty is not None:
                kwargs["frequency_penalty"] = request.frequency_penalty
            if hasattr(request, "presence_penalty") and request.presence_penalty is not None:
                kwargs["presence_penalty"] = request.presence_penalty

            # Handle seed: generate random seed if not provided (do not mutate value object)
            if hasattr(request, "chat_params") and request.chat_params is not None:
                seed = request.chat_params.seed
                if seed is None:
                    # Generate random seed for this request
                    seed = random.randint(0, 2**32 - 1)
                kwargs["seed"] = seed

            result = await self._client.chat.completions.create(**kwargs)

            if isinstance(result, StubAsyncStream):
                raise TypeError("Expected ChatCompletion, got stream")

            return ChatCompletionResult.model_validate(result.model_dump())

        except RateLimitError as e:
            raise AppException(ExternalApiErrorCode.OPENAI_RATE_LIMIT, str(e)) from e
        except APITimeoutError as e:
            raise AppException(ExternalApiErrorCode.OPENAI_TIMEOUT, str(e)) from e
        except BadRequestError as e:
            error_message = str(e).lower()
            if "model" in error_message:
                raise AppException(ChatErrorCode.MODEL_UNAVAILABLE, str(e)) from e
            raise AppException(ExternalApiErrorCode.OPENAI_ERROR, str(e)) from e
        except APIError as e:
            raise AppException(ExternalApiErrorCode.OPENAI_ERROR, str(e)) from e
        except Exception as e:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Failed to complete chat") from e

    async def stream_chat(self, request: Any) -> AsyncGenerator[ChatStreamEvent]:
        """Stream chat using stub (mimics OpenAICompatibleProvider format)."""
        import json
        import random
        from datetime import UTC, datetime

        from filomesa.domain.value_objects.chat_request import ChatStreamRequest
        from filomesa.domain.value_objects.chat_stream_event import StreamMetadataEvent
        from filomesa.domain.value_objects.generation_record import (
            FinishReason,
            GenerationRequestSnapshot,
            GenerationResult,
            GenerationTelemetry,
            normalize_finish_reason,
        )

        if not isinstance(request, ChatStreamRequest):
            raise TypeError(f"Expected ChatStreamRequest, got {type(request)}")

        generation_started_at = datetime.now(UTC)
        first_token_time: datetime | None = None
        prompt_length = sum(len(msg.text_content or "") for msg in request.messages)
        finish_reason: FinishReason | None = None
        chunk_count = 0

        # Calculate prefix_length from the last assistant message (if present)
        prefix_length: int | None = None
        if request.messages and request.messages[-1].role == "assistant":
            prefix_content = request.messages[-1].text_content or ""
            prefix_length = len(prefix_content) if prefix_content else 0

        try:
            # Build kwargs with only non-None values
            kwargs: dict[str, Any] = {
                "model": request.model,
                "messages": [_msg_to_wire(msg) for msg in request.messages],
                "stream": True,
                "stream_options": {"include_usage": True},
            }

            # Add optional parameters if they exist
            if hasattr(request, "temperature") and request.temperature is not None:
                kwargs["temperature"] = request.temperature
            if hasattr(request, "max_tokens") and request.max_tokens is not None:
                kwargs["max_tokens"] = request.max_tokens
            if hasattr(request, "top_p") and request.top_p is not None:
                kwargs["top_p"] = request.top_p
            if hasattr(request, "frequency_penalty") and request.frequency_penalty is not None:
                kwargs["frequency_penalty"] = request.frequency_penalty
            if hasattr(request, "presence_penalty") and request.presence_penalty is not None:
                kwargs["presence_penalty"] = request.presence_penalty

            # Handle seed: generate random seed if not provided (do not mutate value object)
            if hasattr(request, "chat_params") and request.chat_params is not None:
                seed = request.chat_params.seed
                if seed is None:
                    # Generate random seed for this request
                    seed = random.randint(0, 2**32 - 1)
                kwargs["seed"] = seed

            result = await self._client.chat.completions.create(**kwargs)

            if not isinstance(result, StubAsyncStream):
                raise TypeError("Expected stream, got ChatCompletion")

            async for chunk in result:
                if chunk_count == 0 and first_token_time is None:
                    first_token_time = datetime.now(UTC)
                    time_to_first_token_ms = int((first_token_time - generation_started_at).total_seconds() * 1000)
                    yield StreamMetadataEvent(
                        generation_request=GenerationRequestSnapshot(
                            model=request.model,
                            prompt_length=prompt_length,
                            prefix_length=prefix_length,
                            chat_params=request.chat_params,
                        ),
                        generation_telemetry=GenerationTelemetry(
                            started_at=generation_started_at,
                            time_to_first_token_ms=time_to_first_token_ms,
                        ),
                    )

                chunk_count += 1

                # Capture finish_reason from the last chunk
                if chunk.choices and chunk.choices[0].finish_reason:
                    finish_reason = normalize_finish_reason(chunk.choices[0].finish_reason)

                # Yield chunk data
                chunk_data = f"data: {chunk.model_dump_json()}\n\n"
                yield event_from_sse_fixture(chunk_data)

            # Send final metadata
            generation_completed_at = datetime.now(UTC)
            time_to_first_token_ms = (
                int((first_token_time - generation_started_at).total_seconds() * 1000) if first_token_time else None
            )
            yield StreamMetadataEvent(
                generation_request=GenerationRequestSnapshot(
                    model=request.model,
                    prompt_length=prompt_length,
                    prefix_length=prefix_length,
                    chat_params=request.chat_params,
                ),
                generation_result=GenerationResult(finish_reason=finish_reason) if finish_reason is not None else None,
                generation_telemetry=GenerationTelemetry(
                    started_at=generation_started_at,
                    completed_at=generation_completed_at,
                    time_to_first_token_ms=time_to_first_token_ms,
                ),
            )

        except RateLimitError as e:
            from filomesa.domain.errors.codes import ExternalApiErrorCode

            error_data = _stream_error_payload(ExternalApiErrorCode.OPENAI_RATE_LIMIT, str(e), "rate_limit_error")
            yield event_from_sse_fixture(f"data: {json.dumps(error_data)}\n\n")
        except APITimeoutError as e:
            from filomesa.domain.errors.codes import ExternalApiErrorCode

            error_data = _stream_error_payload(ExternalApiErrorCode.OPENAI_TIMEOUT, str(e), "timeout_error")
            yield event_from_sse_fixture(f"data: {json.dumps(error_data)}\n\n")
        except BadRequestError as e:
            from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode

            error_message = str(e).lower()
            if "model" in error_message:
                error_data = _stream_error_payload(ChatErrorCode.MODEL_UNAVAILABLE, str(e), "model_error")
            else:
                error_data = _stream_error_payload(ExternalApiErrorCode.OPENAI_ERROR, str(e), "api_error")
            yield event_from_sse_fixture(f"data: {json.dumps(error_data)}\n\n")
        except APIError as e:
            from filomesa.domain.errors.codes import ExternalApiErrorCode

            error_data = _stream_error_payload(ExternalApiErrorCode.OPENAI_ERROR, str(e), "api_error")
            yield event_from_sse_fixture(f"data: {json.dumps(error_data)}\n\n")
        except Exception as e:
            from filomesa.domain.errors.codes import ServerErrorCode

            error_data = _stream_error_payload(ServerErrorCode.INTERNAL_ERROR, str(e), "streaming_error")
            yield event_from_sse_fixture(f"data: {json.dumps(error_data)}\n\n")
        finally:
            # Always yield the done signal
            yield event_from_sse_fixture("data: [DONE]\n\n")

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        """Stream model status (stub: no-op, never yields)."""

        async def _noop() -> AsyncGenerator[ModelStatusSnapshot]:
            if _NEVER_YIELDS:
                yield ModelStatusSnapshot()

        return _noop()

    @property
    def supports_model_management(self) -> bool:
        return True

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        """Load model (stub does nothing)."""
        pass

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        """Unload model (stub does nothing)."""
        pass

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: WireModelId | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        """Stream chat from messages stub by converting parameters to ChatStreamRequest."""
        from filomesa.domain.value_objects.chat_request import ChatStreamRequest

        provider_messages: list[ProviderMessage] = []
        for msg in messages:
            provider_messages.append(
                ProviderMessage(
                    role=msg.role,
                    text_content=msg.text_content,
                )
            )

        request = ChatStreamRequest(
            model=model,
            model_reference=model_reference,
            messages=provider_messages,
            temperature=params.temperature if params else None,
            max_tokens=params.max_tokens if params else None,
            top_p=params.top_p if params else None,
            top_k=getattr(params, "top_k", None) if params else None,
            stop=params.stop if params else None,
            chat_params=params,
        )
        return self.stream_chat(request)
