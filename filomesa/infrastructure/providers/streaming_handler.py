"""Streaming chat completion handler for OpenAI-compatible providers."""

import random
from collections.abc import AsyncGenerator, Awaitable
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionChunk

from filomesa.domain.constants import ProviderSeedSettings, SystemConfigDefaults
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import (
    ChatStreamEvent,
    DoneEvent,
    ModelLoadingEvent,
    ProviderChunkEvent,
)
from filomesa.domain.value_objects.generation_record import FinishReason, normalize_finish_reason
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderModelId, TokenCount
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.streaming_error import StreamingErrorType
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.providers.reasoning_envelope import normalize_reasoning_envelope
from filomesa.infrastructure.providers.stream_cleanup import close_provider_stream
from filomesa.infrastructure.providers.stream_content_normalization import ProviderContentStreamState
from filomesa.infrastructure.providers.streaming_chunk_projection import (
    UnknownProviderChunkFields,
    project_provider_chunk,
)
from filomesa.infrastructure.providers.streaming_chunk_reader import (
    raise_stream_interrupted_error,
    read_stream_chunk,
)
from filomesa.infrastructure.providers.streaming_error_classifier import classify_stream_error
from filomesa.infrastructure.providers.streaming_error_serializer import (
    format_stream_error,
    log_stream_error,
)
from filomesa.infrastructure.providers.streaming_events import LlamaSwapLoadingParser
from filomesa.infrastructure.providers.streaming_metadata import build_early_metadata, build_final_metadata

logger = get_logger(__name__)


@runtime_checkable
class _AsyncChunkStream(Protocol):
    """Minimum upstream stream contract needed by the handler."""

    def __anext__(self) -> Awaitable[object]: ...  # pragma: no cover


@runtime_checkable
class _InferencePauseReader(Protocol):
    """Observed upstream pause for a provider-local model, used to attribute pause rejections."""

    def is_model_paused(self, provider_model_id: ProviderModelId) -> bool: ...  # pragma: no cover


@runtime_checkable
class _ModelStateReader(Protocol):
    """Minimum model-management contract needed for readiness-based timeouts."""

    async def get_model_state(self, provider_model_id: ProviderModelId) -> str | None: ...  # pragma: no cover


class StreamingChatHandler:
    """Handles streaming chat completion logic for OpenAI-compatible providers."""

    def __init__(
        self,
        openai_client: AsyncOpenAI,
        first_token_timeout: float = SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT,
        inter_chunk_timeout: float = SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT,
        stream_model_load_timeout_seconds: DurationSeconds = (
            SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
        ),
        model_state_reader: _ModelStateReader | None = None,
        inference_pause_reader: _InferencePauseReader | None = None,
        provider_type: ProviderType = ProviderType.OPENAI_COMPATIBLE,
    ) -> None:
        self._openai_client = openai_client
        self._first_token_timeout = first_token_timeout
        self._inter_chunk_timeout = inter_chunk_timeout
        self._model_load_timeout = stream_model_load_timeout_seconds
        self._model_state_reader = model_state_reader
        self._inference_pause_reader = inference_pause_reader
        self._provider_type = provider_type

    async def stream_chat(
        self, request: ChatStreamRequest, api_payload: dict[str, Any]
    ) -> AsyncGenerator[ChatStreamEvent]:
        """Handle streaming chat completion.

        Args:
            request: Type-safe chat streaming request
            api_payload: API request payload

        Returns:
            Async generator of streaming completion data
        """
        generation_started_at = datetime.now(UTC)
        prompt_length = sum(len(msg.text_content or "") for msg in request.messages)
        prefix_length = self._get_prefix_length(request)
        actual_seed = self._resolve_seed(request, api_payload)
        stream_payload = self._build_stream_payload(api_payload, actual_seed)
        content_state = ProviderContentStreamState()

        response_stream = self._stream_response(
            request=request,
            stream_payload=stream_payload,
            generation_started_at=generation_started_at,
            prompt_length=prompt_length,
            prefix_length=prefix_length,
            actual_seed=actual_seed,
            content_state=content_state,
        )
        try:
            async for chunk_data in response_stream:
                yield chunk_data
            logger.debug(f"Streaming chat completion finished for model: {request.model}")
            yield DoneEvent()
        except Exception as e:
            pending = content_state.finish()
            if pending is not None:
                yield pending
            app_error, error_message, error_type = self._classify_stream_error(e, stream_payload)
            log_stream_error(logger, error_message, app_error)
            yield format_stream_error(app_error, error_type)
            yield DoneEvent()
        finally:
            try:
                await response_stream.aclose()
            except Exception:
                logger.warning("Streaming response cleanup failed", exc_info=True)

    def _get_prefix_length(self, request: ChatStreamRequest) -> int | None:
        if request.messages and request.messages[-1].role == "assistant":
            prefix_content = request.messages[-1].text_content or ""
            return len(prefix_content) if prefix_content else 0
        return None

    def _resolve_seed(self, request: ChatStreamRequest, api_payload: dict[str, Any]) -> int | None:
        if request.chat_params is None:
            return None
        if request.chat_params.seed is not None:
            return request.chat_params.seed
        # RequestPayloadBuilder already generated a random seed for this payload
        # when none was explicitly provided; reuse it instead of generating a
        # second, different random seed that would silently discard the first.
        payload_seed = api_payload.get("seed")
        if isinstance(payload_seed, int):
            return payload_seed
        return random.randint(0, ProviderSeedSettings.MAX_UINT32_SEED)

    def _build_stream_payload(self, api_payload: dict[str, Any], seed: int | None) -> dict[str, Any]:
        stream_payload = {**api_payload, "stream": True}
        stream_payload.setdefault("stream_options", {"include_usage": True})
        if seed is not None:
            stream_payload["seed"] = seed
        return stream_payload

    def _classify_stream_error(
        self, error: Exception, stream_payload: dict[str, Any]
    ) -> tuple[AppException, str, StreamingErrorType]:
        model = stream_payload.get("model")
        inference_paused = (
            self._inference_pause_reader is not None
            and isinstance(model, str)
            and self._inference_pause_reader.is_model_paused(model)
        )
        return classify_stream_error(error, stream_payload, inference_paused=inference_paused)

    async def _stream_response(
        self,
        request: ChatStreamRequest,
        stream_payload: dict[str, Any],
        generation_started_at: datetime,
        prompt_length: int,
        prefix_length: int | None,
        actual_seed: int | None,
        content_state: ProviderContentStreamState,
    ) -> AsyncGenerator[ChatStreamEvent]:
        stream = await self._openai_client.chat.completions.create(**stream_payload)  # pyright: ignore[reportUnknownVariableType, reportCallIssue, reportArgumentType]  # OpenAI SDK returns stream with complex typing and unpacking dict params
        prompt_tokens: TokenCount | None = None
        completion_tokens: TokenCount | None = None
        finish_reason: FinishReason | None = None
        completion_marker_received = False
        first_token_time: datetime | None = None
        chunk_count = 0
        loading_progress_received = False
        generation_output_started = False
        unknown_chunk_fields = UnknownProviderChunkFields()
        loading_parser = LlamaSwapLoadingParser()

        if not isinstance(stream, _AsyncChunkStream):
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR, "OpenAI streaming endpoint returned a non-stream response"
            )
        try:
            first_token_timeout, timeout_kind = await self._resolve_first_token_timeout(request.model)

            while True:
                stream_item = await read_stream_chunk(
                    stream,
                    request.model,
                    chunk_count,
                    first_token_timeout,
                    self._inter_chunk_timeout,
                    timeout_kind,
                    self._provider_type,
                    loading_parser,
                )
                if stream_item is None:
                    _require_completion_marker(
                        completion_marker_received,
                        chunk_count,
                        loading_progress_received=loading_progress_received,
                        generation_output_started=generation_output_started,
                    )
                    break
                if isinstance(stream_item, ModelLoadingEvent):
                    loading_progress_received = True
                    yield stream_item
                    continue
                chunk = stream_item
                prompt_tokens, completion_tokens = self._extract_usage(chunk, prompt_tokens, completion_tokens)
                if chunk_count == 0 and first_token_time is None:
                    first_token_time = datetime.now(UTC)
                    yield build_early_metadata(
                        request=request,
                        generation_started_at=generation_started_at,
                        first_token_time=first_token_time,
                        prompt_length=prompt_length,
                        prefix_length=prefix_length,
                        prompt_tokens=prompt_tokens,
                        actual_seed=actual_seed,
                    )

                chunk_count += 1
                generation_output_started = generation_output_started or _has_generation_output(chunk)
                completion_marker_received = completion_marker_received or any(
                    choice.finish_reason is not None for choice in chunk.choices
                )
                finish_reason = self._update_finish_reason(chunk, finish_reason)
                for choice in chunk.choices:
                    normalize_reasoning_envelope(choice.delta)
                projected_chunk = project_provider_chunk(chunk.model_dump(exclude_unset=True), unknown_chunk_fields)
                event = ProviderChunkEvent.model_validate(projected_chunk)
                yield content_state.normalize(event)
        finally:
            try:
                await close_provider_stream(stream, logger=logger, provider_name="OpenAI-compatible")
            except Exception:
                logger.warning("Provider stream cleanup raised unexpectedly", exc_info=True)
            unknown_chunk_fields.log()

        pending = content_state.finish()
        if pending is not None:
            yield pending

        yield build_final_metadata(
            request=request,
            generation_started_at=generation_started_at,
            first_token_time=first_token_time,
            prompt_length=prompt_length,
            prefix_length=prefix_length,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            finish_reason=finish_reason,
            actual_seed=actual_seed,
        )

    async def _resolve_first_token_timeout(self, model: ProviderModelId) -> tuple[float, str]:
        if self._model_state_reader is None:
            return self._first_token_timeout, "first_token"

        try:
            model_state = await self._model_state_reader.get_model_state(model)
        except Exception as e:
            logger.warning(f"Failed to determine model state for {model}: {e}")
            return self._first_token_timeout, "first_token"

        return (
            (self._model_load_timeout, "model_load")
            if model_state == "starting"
            else (
                self._first_token_timeout,
                "first_token",
            )
        )

    @staticmethod
    def _extract_usage(
        chunk: ChatCompletionChunk,
        prompt_tokens: TokenCount | None,
        completion_tokens: TokenCount | None,
    ) -> tuple[TokenCount | None, TokenCount | None]:
        if chunk.usage is None:
            return prompt_tokens, completion_tokens
        return chunk.usage.prompt_tokens, chunk.usage.completion_tokens

    @staticmethod
    def _update_finish_reason(chunk: ChatCompletionChunk, finish_reason: FinishReason | None) -> FinishReason | None:
        if chunk.choices and chunk.choices[0].finish_reason:
            raw = chunk.choices[0].finish_reason
            normalized = normalize_finish_reason(raw)
            if normalized is FinishReason.OTHER:
                logger.warning("Provider returned an unknown finish_reason; normalized to 'other': %r", raw)
            return normalized
        return finish_reason


def _has_generation_output(chunk: ChatCompletionChunk) -> bool:
    """Return whether a provider chunk contains user-visible generation output."""
    for choice in chunk.choices:
        delta = choice.delta
        for field_name in ("content", "reasoning_content", "refusal", "tool_calls", "function_call", "audio"):
            value = getattr(delta, field_name, None)
            if _has_output_value(value):
                return True
    return False


def _has_output_value(value: object) -> bool:
    if isinstance(value, str):
        return bool(value)
    if isinstance(value, list | dict):
        return bool(value)
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return bool(model_dump(exclude_none=True))
    return False


def _require_completion_marker(
    completion_marker_received: bool,
    chunk_count: int,
    *,
    loading_progress_received: bool = False,
    generation_output_started: bool = False,
) -> None:
    """Reject provider EOF unless a finish_reason chunk has been received."""
    if not completion_marker_received:
        phase = "provider_load_eof" if loading_progress_received and not generation_output_started else "provider_eof"
        raise_stream_interrupted_error(None, phase, chunk_count)
