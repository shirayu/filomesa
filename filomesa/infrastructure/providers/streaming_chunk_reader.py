"""Read and classify chunks from an OpenAI-compatible provider stream."""

import asyncio
from collections.abc import Awaitable
from typing import Never, Protocol

from openai import APIConnectionError, APITimeoutError
from openai.types.chat import ChatCompletionChunk

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_stream_event import ModelLoadingEvent
from filomesa.domain.value_objects.generation_record import StreamFailurePhase
from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.providers.streaming_error_serializer import log_stream_error
from filomesa.infrastructure.providers.streaming_events import (
    LlamaSwapLoadingParser,
    build_model_loading_event,
    is_model_loading_chunk,
)

logger = get_logger(__name__)


class AsyncChunkStream(Protocol):
    """Minimum upstream stream contract needed for one chunk read."""

    def __anext__(self) -> Awaitable[object]: ...  # pragma: no cover


async def read_stream_chunk(
    stream: AsyncChunkStream,
    model: ProviderModelId,
    chunk_count: int,
    first_token_timeout: float,
    inter_chunk_timeout: float,
    timeout_kind: str,
    provider_type: ProviderType,
    loading_parser: LlamaSwapLoadingParser,
) -> ChatCompletionChunk | ModelLoadingEvent | None:
    """Read one chunk, applying the timeout appropriate for its position."""
    timeout = first_token_timeout if chunk_count == 0 else inter_chunk_timeout
    current_timeout_kind = timeout_kind if chunk_count == 0 else "inter_chunk"
    try:
        async with asyncio.timeout(timeout):
            try:
                raw_chunk = await stream.__anext__()
            except StopAsyncIteration:
                return None
            except APITimeoutError:
                raise
            except APIConnectionError as exc:
                raise_stream_interrupted_error(exc, StreamFailurePhase.PROVIDER_DISCONNECT, chunk_count)
    except TimeoutError as exc:
        raise_stream_timeout_error(exc, model, chunk_count, timeout, current_timeout_kind)

    chunk = raw_chunk if isinstance(raw_chunk, ChatCompletionChunk) else ChatCompletionChunk.model_validate(raw_chunk)
    if provider_type is ProviderType.LLAMA_SWAP and is_model_loading_chunk(chunk):
        delta = chunk.choices[0].delta
        message = getattr(delta, "reasoning_content", None)
        return build_model_loading_event(message if isinstance(message, str) else None, loading_parser)
    return chunk


def raise_stream_timeout_error(
    exc: TimeoutError,
    model: ProviderModelId,
    chunk_count: int,
    timeout: float,
    timeout_kind: str,
) -> Never:
    """Raise the domain error for an idle provider stream."""
    phase = StreamFailurePhase.FIRST_TOKEN if chunk_count == 0 else StreamFailurePhase.INTER_CHUNK
    error = AppException(
        ExternalApiErrorCode.OPENAI_TIMEOUT,
        f"Stream stalled: no chunk received within {timeout}s ({phase})",
        context={
            "phase": phase.value,
            "timeout_kind": timeout_kind,
            "timeout_seconds": timeout,
            "chunk_count": chunk_count,
        },
    )
    log_stream_error(logger, f"OpenAI-compatible stream idle timeout ({timeout_kind}, {timeout}s)", error)
    raise error from exc


def raise_stream_interrupted_error(
    exc: APIConnectionError | None,
    phase: StreamFailurePhase,
    chunk_count: int,
) -> Never:
    """Raise a typed error when the provider stream ends before its completion marker."""
    error = AppException(
        ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED,
        "Provider stream ended before completion.",
        context={"phase": phase.value, "chunk_count": chunk_count},
    )
    log_stream_error(logger, f"OpenAI-compatible provider stream interrupted ({phase})", error)
    if exc is not None:
        raise error from exc
    raise error


def require_completion_marker(
    completion_marker_received: bool,
    chunk_count: int,
    *,
    loading_progress_received: bool = False,
    generation_output_started: bool = False,
) -> None:
    """Reject provider EOF unless a finish_reason chunk has been received."""
    if not completion_marker_received:
        phase = (
            StreamFailurePhase.PROVIDER_LOAD_EOF
            if loading_progress_received and not generation_output_started
            else StreamFailurePhase.PROVIDER_EOF
        )
        raise_stream_interrupted_error(None, phase, chunk_count)
