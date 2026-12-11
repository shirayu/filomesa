"""Independent acceptance tests for streaming error correlation."""

import logging
from uuid import UUID

import pytest

from filomesa.domain.errors.codes import ExternalApiErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.value_objects.streaming_error import STREAMING_ERROR_DETAIL_MAX_LENGTH, StreamingErrorType
from filomesa.infrastructure.error_context import (
    ErrorRuntimeContext,
    bind_error_runtime_context,
    reset_error_runtime_context,
)
from filomesa.infrastructure.providers.streaming_error_serializer import format_stream_error, log_stream_error


def test_stream_terminal_error_reuses_request_occurrence_context() -> None:
    occurrence = ErrorOccurrenceContext(
        error_id=UUID("33333333-3333-4333-8333-333333333333"),
        request_correlation_id=UUID("44444444-4444-4444-8444-444444444444"),
        timestamp="2026-01-01T00:00:00+00:00",
    )
    token = bind_error_runtime_context(ErrorRuntimeContext(occurrence, debug_enabled=False))
    try:
        chunk = format_stream_error(
            AppException(ExternalApiErrorCode.OPENAI_TIMEOUT, "stream timeout"),
            StreamingErrorType.TIMEOUT_ERROR,
        )
    finally:
        reset_error_runtime_context(token)

    assert chunk.data.error.error_id == occurrence.error_id
    assert chunk.data.error.request_correlation_id == occurrence.request_correlation_id


def test_log_stream_error_includes_message_and_traceback(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("test.streaming_error_serializer")
    error = AppException(ExternalApiErrorCode.OPENAI_TIMEOUT, "stream stalled")

    with caplog.at_level("ERROR", logger=logger.name):
        log_stream_error(logger, "Streaming chat failed", error)

    record = caplog.records[-1]
    assert getattr(record, "error_message", None) == "stream stalled"


def test_log_stream_error_without_message_omits_error_message_field(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("test.streaming_error_serializer")
    error = AppException(ServerErrorCode.INTERNAL_ERROR)

    with caplog.at_level("ERROR", logger=logger.name):
        log_stream_error(logger, "Streaming chat failed", error)

    record = caplog.records[-1]
    assert not hasattr(record, "error_message")


@pytest.mark.parametrize(
    ("detail", "expected"),
    [
        ("", None),
        ("a" * 1000, "a" * 1000),
        ("a" * 1001, "a" * 999 + "…"),
        ("  provider\terror\nreason  ", "provider error reason"),
        ("first\x00second", "first second"),
    ],
)
def test_stream_error_projects_bounded_single_line_detail(detail: str, expected: str | None) -> None:
    error = AppException(ExternalApiErrorCode.OPENAI_ERROR, detail)

    stream_error = format_stream_error(error, StreamingErrorType.API_ERROR).data.error

    assert STREAMING_ERROR_DETAIL_MAX_LENGTH == 1000
    assert stream_error.detail == expected


def test_stream_error_projects_only_allowlisted_context() -> None:
    error = AppException(
        ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED,
        "provider disconnected",
        context={
            "status_code": 404,
            "error_type": "not_found_error",
            "provider_code": "model_not_found",
            "phase": "inter_chunk",
            "timeout_kind": "inter_chunk",
            "timeout_seconds": 0.5,
            "chunk_count": 3,
            "authorization": "Bearer secret",
            "request_body": "user prompt",
            "response_body": "raw upstream payload",
            "stack": "traceback",
        },
    )

    stream_error = format_stream_error(error, StreamingErrorType.API_ERROR).data.error

    assert stream_error.context == {
        "status_code": 404,
        "error_type": "not_found_error",
        "provider_code": "model_not_found",
        "phase": "inter_chunk",
        "timeout_kind": "inter_chunk",
        "timeout_seconds": 0.5,
        "chunk_count": 3,
    }
    serialized = stream_error.model_dump_json()
    for secret in ("Bearer secret", "user prompt", "raw upstream payload", "traceback"):
        assert secret not in serialized
