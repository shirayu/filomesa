"""Metadata SSE frame builders for OpenAI-compatible streaming."""

from datetime import UTC, datetime

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import StreamMetadataEvent
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
    TokenUsage,
)
from filomesa.domain.value_objects.identifiers import TokenCount


def build_early_metadata(
    request: ChatStreamRequest,
    generation_started_at: datetime,
    first_token_time: datetime,
    prompt_length: int,
    prefix_length: int | None,
    prompt_tokens: TokenCount | None,
    actual_seed: int | None,
) -> StreamMetadataEvent:
    time_to_first_token_ms = int((first_token_time - generation_started_at).total_seconds() * 1000)
    metadata_chat_params = (
        request.chat_params.model_copy(update={"seed": actual_seed})
        if request.chat_params and actual_seed is not None
        else request.chat_params
    )
    generation_request = GenerationRequestSnapshot(
        model=request.model_reference or request.model,
        prompt_length=prompt_length,
        prefix_length=prefix_length,
        chat_params=metadata_chat_params,
        provider_request_options=request.provider_request_options,
    )
    generation_telemetry = GenerationTelemetry(
        started_at=generation_started_at,
        time_to_first_token_ms=time_to_first_token_ms,
    )
    generation_result = (
        GenerationResult(token_usage=TokenUsage(prompt_tokens=prompt_tokens)).model_dump(mode="json", exclude_none=True)
        if prompt_tokens is not None
        else None
    )
    return StreamMetadataEvent(
        generation_request=generation_request,
        generation_result=GenerationResult.model_validate(generation_result) if generation_result is not None else None,
        generation_telemetry=generation_telemetry,
    )


def build_final_metadata(
    request: ChatStreamRequest,
    generation_started_at: datetime,
    first_token_time: datetime | None,
    prompt_length: int,
    prefix_length: int | None,
    prompt_tokens: TokenCount | None,
    completion_tokens: TokenCount | None,
    finish_reason: FinishReason | None,
    actual_seed: int | None,
) -> StreamMetadataEvent:
    metadata_chat_params = (
        request.chat_params.model_copy(update={"seed": actual_seed})
        if request.chat_params and actual_seed is not None
        else request.chat_params
    )
    generation_completed_at = datetime.now(UTC)
    time_to_first_token_ms = (
        int((first_token_time - generation_started_at).total_seconds() * 1000) if first_token_time else None
    )
    total_tokens = (
        (prompt_tokens or 0) + (completion_tokens or 0)
        if prompt_tokens is not None and completion_tokens is not None
        else None
    )
    token_usage = TokenUsage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
    )
    generation_request = GenerationRequestSnapshot(
        model=request.model_reference or request.model,
        prompt_length=prompt_length,
        prefix_length=prefix_length,
        chat_params=metadata_chat_params,
        provider_request_options=request.provider_request_options,
    )
    generation_result = GenerationResult(
        finish_reason=finish_reason,
        token_usage=token_usage,
    )
    generation_telemetry = GenerationTelemetry(
        started_at=generation_started_at,
        completed_at=generation_completed_at,
        time_to_first_token_ms=time_to_first_token_ms,
    )
    return StreamMetadataEvent(
        generation_request=generation_request,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
    )
