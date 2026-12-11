"""Classification of provider exceptions raised while streaming chat."""

from __future__ import annotations

from typing import Any

from openai import APIConnectionError, APIError, APITimeoutError, BadRequestError, RateLimitError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.streaming_error import StreamingErrorType
from filomesa.infrastructure.providers.error_handler import OpenAIErrorHandler
from filomesa.infrastructure.providers.streaming_error_serializer import get_streaming_error_type


def to_app_exception(
    exc: Exception,
    operation: str,
    *,
    request_payload: dict[str, Any] | None = None,
    inference_paused: bool = False,
) -> AppException:
    """Convert a provider exception, falling back to an internal error if the handler does not raise."""
    try:
        OpenAIErrorHandler.handle_api_error(
            exc, operation, request_payload=request_payload, inference_paused=inference_paused
        )
    except AppException as app_exc:
        return app_exc
    return AppException(ServerErrorCode.INTERNAL_ERROR, f"Failed to {operation}")


def classify_stream_error(
    error: Exception, stream_payload: dict[str, Any], *, inference_paused: bool
) -> tuple[AppException, str, StreamingErrorType]:
    """Return the application error, its log message, and the streaming error type."""
    if isinstance(error, AppException):
        return error, "Streaming chat failed", get_streaming_error_type(error)

    app_error = to_app_exception(
        error, "stream chat", request_payload=stream_payload, inference_paused=inference_paused
    )
    if isinstance(error, RateLimitError):
        return (
            app_error,
            "OpenAI-compatible API rate limit exceeded during streaming",
            StreamingErrorType.RATE_LIMIT_ERROR,
        )
    if isinstance(error, APITimeoutError):
        return app_error, "OpenAI-compatible API timeout during streaming", StreamingErrorType.TIMEOUT_ERROR
    if isinstance(error, APIConnectionError):
        return (
            app_error,
            "OpenAI-compatible API connection failed during streaming",
            get_streaming_error_type(app_error),
        )
    if isinstance(error, BadRequestError):
        return app_error, "Bad request during streaming", get_streaming_error_type(app_error)
    if isinstance(error, APIError):
        return app_error, "OpenAI-compatible API error during streaming", get_streaming_error_type(app_error)
    return app_error, "Error in streaming chat completion", StreamingErrorType.STREAMING_ERROR
