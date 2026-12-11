"""Regression tests for error occurrence observability contracts."""

from datetime import UTC, datetime
from uuid import UUID

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.errors.response import ErrorDebugDetails, ErrorResponseData


def test_error_response_keeps_occurrence_and_request_id_separate() -> None:
    occurrence = ErrorOccurrenceContext(
        error_id=UUID("11111111-1111-4111-8111-111111111111"),
        request_correlation_id=UUID("22222222-2222-4222-8222-222222222222"),
        timestamp=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    )

    response = ErrorResponseData.from_exception(
        AppException(AuthErrorCode.INVALID_CREDENTIALS, "invalid credentials"),
        occurrence_context=occurrence,
    )

    assert response.error_id == occurrence.error_id
    assert response.request_correlation_id == occurrence.request_correlation_id
    assert response.to_dict()["error_id"] == str(occurrence.error_id)


def test_error_response_debug_is_optional_and_structured() -> None:
    response = ErrorResponseData.from_exception(
        AppException(AuthErrorCode.INVALID_CREDENTIALS, "invalid credentials"),
        debug=ErrorDebugDetails(exception_type="AppException", operation="authenticate"),
    )

    payload = response.to_dict()

    assert payload["debug"] == {
        "exception_type": "AppException",
        "message": None,
        "stack": None,
        "source_location": None,
        "operation": "authenticate",
        "resource_identity": None,
        "provider_status": None,
        "provider_code": None,
        "validation_path": None,
        "stream_phase": None,
    }


def test_occurrence_log_fields_include_all_optional_identities() -> None:
    occurrence = ErrorOccurrenceContext.create(
        request_correlation_id=UUID("22222222-2222-4222-8222-222222222222"),
        action_id=UUID("33333333-3333-4333-8333-333333333333"),
        session_id=UUID("44444444-4444-4444-8444-444444444444"),
        timestamp="2026-01-01T00:00:00+00:00",
    )

    assert occurrence.to_log_fields() == {
        "error_id": str(occurrence.error_id),
        "request_correlation_id": "22222222-2222-4222-8222-222222222222",
        "action_id": "33333333-3333-4333-8333-333333333333",
        "session_id": "44444444-4444-4444-8444-444444444444",
        "timestamp": "2026-01-01T00:00:00+00:00",
    }
