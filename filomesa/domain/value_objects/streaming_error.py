"""Streaming error value objects for SSE format."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from unicodedata import category

from pydantic import BaseModel, Field

from filomesa.domain.errors.codes import ChatErrorCode, ErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.errors.response import ErrorDebugDetails, ErrorResponseData

STREAMING_ERROR_DETAIL_MAX_LENGTH = 1000


class StreamingErrorContextKey(StrEnum):
    """Closed vocabulary of structured provider diagnostics allowed in a public SSE error context."""

    STATUS_CODE = "status_code"
    ERROR_TYPE = "error_type"
    PROVIDER_CODE = "provider_code"
    PHASE = "phase"
    TIMEOUT_KIND = "timeout_kind"
    TIMEOUT_SECONDS = "timeout_seconds"
    CHUNK_COUNT = "chunk_count"
    # Provider-neutral context-overflow diagnostics, both measured in tokens. The names avoid the
    # word "token" because the frontend redacts context keys containing it.
    PROMPT_LENGTH = "prompt_length"
    CONTEXT_LIMIT = "context_limit"


class StreamingErrorContextValueKind(StrEnum):
    """Closed vocabulary of value shapes the SSE error context accepts."""

    STRING = "string"
    INTEGER = "integer"
    POSITIVE_INTEGER = "positive_integer"
    NUMBER = "number"
    STRING_OR_INTEGER = "string_or_integer"


STREAMING_ERROR_CONTEXT_VALUE_KINDS: Mapping[StreamingErrorContextKey, StreamingErrorContextValueKind] = {
    StreamingErrorContextKey.STATUS_CODE: StreamingErrorContextValueKind.INTEGER,
    StreamingErrorContextKey.ERROR_TYPE: StreamingErrorContextValueKind.STRING,
    StreamingErrorContextKey.PROVIDER_CODE: StreamingErrorContextValueKind.STRING_OR_INTEGER,
    StreamingErrorContextKey.PHASE: StreamingErrorContextValueKind.STRING,
    StreamingErrorContextKey.TIMEOUT_KIND: StreamingErrorContextValueKind.STRING,
    StreamingErrorContextKey.TIMEOUT_SECONDS: StreamingErrorContextValueKind.NUMBER,
    StreamingErrorContextKey.CHUNK_COUNT: StreamingErrorContextValueKind.INTEGER,
    StreamingErrorContextKey.PROMPT_LENGTH: StreamingErrorContextValueKind.POSITIVE_INTEGER,
    StreamingErrorContextKey.CONTEXT_LIMIT: StreamingErrorContextValueKind.POSITIVE_INTEGER,
}

# Keys that are only meaningful together: if either is missing or invalid, both are omitted.
STREAMING_ERROR_CONTEXT_PAIRED_KEYS: tuple[StreamingErrorContextKey, ...] = (
    StreamingErrorContextKey.PROMPT_LENGTH,
    StreamingErrorContextKey.CONTEXT_LIMIT,
)


def _is_valid_context_value(kind: StreamingErrorContextValueKind, value: object) -> bool:
    match kind:
        case StreamingErrorContextValueKind.STRING:
            return isinstance(value, str)
        case StreamingErrorContextValueKind.INTEGER:
            return type(value) is int
        case StreamingErrorContextValueKind.POSITIVE_INTEGER:
            return type(value) is int and value > 0
        case StreamingErrorContextValueKind.NUMBER:
            return type(value) in (int, float)
        case StreamingErrorContextValueKind.STRING_OR_INTEGER:
            return type(value) in (str, int)
    return False  # pragma: no cover - StreamingErrorContextValueKind is a closed enum


def project_streaming_error_context(
    context: Mapping[str, object] | None, error_code: ErrorCode
) -> dict[str, object] | None:
    """Retain only the structured provider diagnostics owned by the SSE contract."""
    if context is None:
        return None
    projected: dict[str, object] = {}
    for key, kind in STREAMING_ERROR_CONTEXT_VALUE_KINDS.items():
        if key.value in context and _is_valid_context_value(kind, context[key.value]):
            projected[key.value] = context[key.value]
    if error_code != ChatErrorCode.CONTEXT_SIZE_EXCEEDED or not all(
        key.value in projected for key in STREAMING_ERROR_CONTEXT_PAIRED_KEYS
    ):
        for key in STREAMING_ERROR_CONTEXT_PAIRED_KEYS:
            projected.pop(key.value, None)
    return projected or None


def project_streaming_error_detail(detail: str | None) -> str | None:
    """Normalize and bound provider detail before it enters a public SSE frame."""
    if detail is None:
        return None
    normalized = "".join(
        " " if character.isspace() or category(character) == "Cc" else character for character in detail
    )
    projected = " ".join(normalized.split())
    if not projected:
        return None
    if len(projected) > STREAMING_ERROR_DETAIL_MAX_LENGTH:
        projected = f"{projected[: STREAMING_ERROR_DETAIL_MAX_LENGTH - 1]}…"
    return projected


class StreamingErrorType(StrEnum):
    """Closed vocabulary for the kind of error emitted in an SSE stream."""

    STREAMING_ERROR = "streaming_error"
    VALIDATION_ERROR = "validation_error"
    RATE_LIMIT_ERROR = "rate_limit_error"
    TIMEOUT_ERROR = "timeout_error"
    API_ERROR = "api_error"
    MODEL_ERROR = "model_error"
    CONTEXT_SIZE_ERROR = "context_size_error"


class StreamingErrorDetail(ErrorResponseData):
    """Streaming error detail for SSE."""

    detail: str | None = Field(max_length=STREAMING_ERROR_DETAIL_MAX_LENGTH, description="Error message")
    type: StreamingErrorType = Field(description="Error type")

    @classmethod
    def from_exception(  # pyright: ignore[reportIncompatibleMethodOverride]  # SSE builder specializes the shared factory discriminator
        cls,
        error: AppException,
        error_type: StreamingErrorType,
        *,
        occurrence_context: ErrorOccurrenceContext | None = None,
        debug: ErrorDebugDetails | None = None,
    ) -> StreamingErrorDetail:
        """Build an SSE error from the shared HTTP error response contract."""
        response = ErrorResponseData.from_exception(
            error,
            occurrence_context=occurrence_context,
            debug=debug,
        )
        response_values = response.model_dump()
        response_values["detail"] = project_streaming_error_detail(response.detail)
        response_values["context"] = project_streaming_error_context(response.context, response.error_code)
        return cls(**response_values, type=error_type)


class StreamingErrorData(BaseModel):
    """Streaming error data in SSE format."""

    error: StreamingErrorDetail = Field(description="Error details")
