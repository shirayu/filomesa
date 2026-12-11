"""Independent acceptance tests for HTTP error occurrence observability."""

import json
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ValidationError
from starlette.requests import Request

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.errors.response import ErrorResponseData
from filomesa.infrastructure.error_context import ErrorRuntimeContext
from filomesa.infrastructure.error_diagnostics import build_error_debug_details
from filomesa.infrastructure.server.exceptions import (
    _app_exception_handler,
    _general_exception_handler,
    _http_exception_handler,
    _validation_exception_handler,
)


def _request(*, debug: bool, environment: str = "development") -> Request:
    settings = SimpleNamespace(environment=environment, error_debug_details_enabled=debug)
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    return Request({"type": "http", "path": "/api/test", "headers": [], "app": app})


@pytest.mark.asyncio
async def test_development_debug_returns_exception_message_verbatim() -> None:
    request = _request(debug=True)
    error = RuntimeError("division by zero while processing request")

    response = await _general_exception_handler(request, error)
    body = bytes(response.body)
    payload = json.loads(body)

    assert response.status_code == 500
    assert payload["error_id"]
    assert payload["debug"]["exception_type"] == "RuntimeError"
    assert payload["debug"]["message"] == "division by zero while processing request"
    assert payload["debug"]["source_location"] == "/api/test"


@pytest.mark.asyncio
async def test_non_development_never_emits_debug() -> None:
    response = await _app_exception_handler(
        _request(debug=True, environment="production"),
        AppException(ValidationErrorCode.FIELD_INVALID, "invalid field"),
    )

    payload = json.loads(bytes(response.body))
    assert "debug" not in payload


@pytest.mark.asyncio
async def test_validation_input_is_not_in_response_or_debug() -> None:
    class SecretModel(BaseModel):
        secret: str = Field(pattern="^expected$", min_length=5)

    try:
        SecretModel(secret="validation-secret")
    except ValidationError as error:
        validation_error = RequestValidationError(errors=error.errors())
    else:  # pragma: no cover
        raise AssertionError("fixture must fail validation")

    response = await _validation_exception_handler(_request(debug=True), validation_error)

    assert "validation-secret" not in bytes(response.body).decode()
    payload = json.loads(bytes(response.body))
    validation_errors = payload["context"]["validation_errors"]
    first_error = next(iter(validation_errors.values()))[0]
    assert first_error.keys() == {"type", "message", "location"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "error_code"),
    [(404, "error.server.notFound"), (405, "error.server.methodNotAllowed")],
)
async def test_framework_not_found_and_method_not_allowed_use_common_envelope(
    status_code: int, error_code: str
) -> None:
    response = await _http_exception_handler(_request(debug=False), HTTPException(status_code=status_code))
    payload = json.loads(bytes(response.body))

    assert response.status_code == status_code
    assert payload["error_code"] == error_code
    assert UUID(payload["error_id"])


@pytest.mark.asyncio
async def test_http_exception_handler_rejects_non_http_exceptions() -> None:
    with pytest.raises(ValueError, match="not an HTTP exception"):
        await _http_exception_handler(_request(debug=False), ValueError("not an HTTP exception"))


@pytest.mark.asyncio
async def test_http_exception_handler_normalizes_invalid_envelope_and_preserves_headers() -> None:
    response = await _http_exception_handler(
        _request(debug=False),
        HTTPException(
            status_code=400,
            detail={"unexpected": "payload"},
            headers={"X-Error-Source": "framework"},
        ),
    )
    payload = json.loads(bytes(response.body))

    assert response.status_code == 400
    assert response.headers["X-Error-Source"] == "framework"
    assert payload["error_code"] == "error.server.internalError"
    assert payload["detail"] is None


@pytest.mark.asyncio
async def test_http_exception_handler_adds_debug_to_valid_envelope() -> None:
    envelope = ErrorResponseData.from_exception(
        AppException(ServerErrorCode.NOT_FOUND, "missing"),
        timestamp="2026-01-01T00:00:00+00:00",
    ).to_dict()

    response = await _http_exception_handler(
        _request(debug=True),
        HTTPException(status_code=404, detail=envelope),
    )
    payload = json.loads(bytes(response.body))

    assert response.status_code == 404
    assert payload["detail"] == "missing"
    assert payload["debug"]["exception_type"] == "HTTPException"
    assert payload["debug"]["source_location"] == "/api/test"


def test_runtime_context_preserves_independent_occurrence_identity() -> None:
    occurrence = ErrorOccurrenceContext(
        error_id=UUID("11111111-1111-4111-8111-111111111111"),
        timestamp="2026-01-01T00:00:00+00:00",
    )
    context = ErrorRuntimeContext(occurrence, debug_enabled=False)

    assert context.occurrence.error_id == occurrence.error_id


def test_provider_code_rejects_unsafe_characters_before_debug_response() -> None:
    error = AppException(
        ValidationErrorCode.FIELD_INVALID,
        "provider failed",
        context={"provider_code": 'provider_payload={"token":"provider-secret"}'},
    )

    debug = build_error_debug_details(error)

    assert debug.provider_code is None
    assert "provider-secret" not in str(debug.provider_code)


@pytest.mark.parametrize(
    ("provider_code", "expected_provider_code"),
    [(503, 503), ("provider/code-1", "provider/code-1"), ("x" * 257, None)],
)
def test_debug_details_allow_integer_and_length_limited_provider_codes(
    provider_code: int | str, expected_provider_code: int | str | None
) -> None:
    debug = build_error_debug_details(
        AppException(
            ValidationErrorCode.FIELD_INVALID,
            context={"status_code": 502, "provider_code": provider_code},
        )
    )

    assert debug.provider_status == 502
    assert debug.provider_code == expected_provider_code


def test_debug_details_rejects_unsafe_diagnostic_labels() -> None:
    debug = build_error_debug_details(
        RuntimeError("provider failed"),
        source_location="/api/test\nAuthorization: secret",
    )

    assert debug.source_location is None


def test_development_debug_message_and_stack_are_not_sanitized() -> None:
    try:
        raise RuntimeError("authorization=Bearer top-secret token=top-secret")
    except RuntimeError as error:
        debug = build_error_debug_details(error)

    assert debug.message == "authorization=Bearer top-secret token=top-secret"
    assert debug.stack is not None
    assert "RuntimeError" in debug.stack
