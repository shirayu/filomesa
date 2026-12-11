"""Streaming error value objects for SSE format."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from unicodedata import category

from pydantic import BaseModel, Field

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.errors.response import ErrorDebugDetails, ErrorResponseData

STREAMING_ERROR_DETAIL_MAX_LENGTH = 1000


_STREAMING_ERROR_CONTEXT_FIELDS = frozenset(
    {"status_code", "error_type", "provider_code", "phase", "timeout_kind", "timeout_seconds", "chunk_count"}
)


def project_streaming_error_context(context: Mapping[str, object] | None) -> dict[str, object] | None:
    """Retain only the structured provider diagnostics owned by the SSE contract."""
    if context is None:
        return None
    projected = {
        key: value
        for key, value in context.items()
        if key in _STREAMING_ERROR_CONTEXT_FIELDS
        and (
            key in {"error_type", "phase", "timeout_kind"}
            and isinstance(value, str)
            or key in {"status_code", "chunk_count"}
            and type(value) is int
            or key == "timeout_seconds"
            and type(value) in (int, float)
            or key == "provider_code"
            and type(value) in (str, int)
        )
    }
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
        response_values["context"] = project_streaming_error_context(response.context)
        return cls(**response_values, type=error_type)


class StreamingErrorData(BaseModel):
    """Streaming error data in SSE format."""

    error: StreamingErrorDetail = Field(description="Error details")
