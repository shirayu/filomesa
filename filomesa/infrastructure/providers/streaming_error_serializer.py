"""Serialization and logging helpers for streaming terminal errors."""

from __future__ import annotations

import logging

from filomesa.domain.errors.codes import ChatErrorCode, ErrorCode, ExternalApiErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_stream_event import StreamErrorEvent
from filomesa.domain.value_objects.streaming_error import StreamingErrorData, StreamingErrorDetail, StreamingErrorType
from filomesa.infrastructure.error_context import get_current_error_runtime_context
from filomesa.infrastructure.error_diagnostics import build_error_debug_details


def format_stream_error(error: AppException, error_type: StreamingErrorType) -> StreamErrorEvent:
    """Build a terminal stream error event using the active occurrence context."""
    runtime_context = get_current_error_runtime_context()
    phase = error.context.get("phase")
    debug = (
        build_error_debug_details(
            error,
            operation="stream chat",
            stream_phase=phase if isinstance(phase, str) else None,
        )
        if runtime_context is not None and runtime_context.debug_enabled
        else None
    )
    error_data = StreamingErrorData(
        error=StreamingErrorDetail.from_exception(
            error,
            error_type,
            occurrence_context=runtime_context.occurrence if runtime_context is not None else None,
            debug=debug,
        )
    )
    return StreamErrorEvent(data=error_data)


def log_stream_error(logger: logging.Logger, message: str, error: AppException) -> None:
    """Log safe metadata with the same occurrence identity as the SSE frame."""
    runtime_context = get_current_error_runtime_context()
    payload = error.to_log_payload(runtime_context.occurrence if runtime_context is not None else None)
    if (error_message := payload.pop("message", None)) is not None:
        payload["error_message"] = error_message
    logger.error(message, extra=payload, exc_info=error.__cause__ or error)


def get_streaming_error_type(error: AppException) -> StreamingErrorType:
    """Map an application error code to its streaming error vocabulary."""
    error_types: dict[ErrorCode, StreamingErrorType] = {
        ValidationErrorCode.FIELD_INVALID: StreamingErrorType.VALIDATION_ERROR,
        ExternalApiErrorCode.OPENAI_TIMEOUT: StreamingErrorType.TIMEOUT_ERROR,
        ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED: StreamingErrorType.API_ERROR,
        ExternalApiErrorCode.OPENAI_RATE_LIMIT: StreamingErrorType.RATE_LIMIT_ERROR,
        ChatErrorCode.CONTEXT_SIZE_EXCEEDED: StreamingErrorType.CONTEXT_SIZE_ERROR,
        ChatErrorCode.MODEL_UNAVAILABLE: StreamingErrorType.MODEL_ERROR,
        ChatErrorCode.INFERENCE_PAUSED: StreamingErrorType.MODEL_ERROR,
        ExternalApiErrorCode.OPENAI_ERROR: StreamingErrorType.API_ERROR,
    }
    return error_types.get(error.error_code, StreamingErrorType.STREAMING_ERROR)
