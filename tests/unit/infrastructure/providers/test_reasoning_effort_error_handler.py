"""OpenAI-compatible reasoning-effort rejection classification tests."""

import httpx2
import pytest
from openai import BadRequestError

from filomesa.domain.errors.codes import ExternalApiErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.providers.error_handler import OpenAIErrorHandler


def _response(status_code: int) -> httpx2.Response:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    return httpx2.Response(status_code, request=request)


def _request(value: str = "max") -> dict[str, object]:
    return {"reasoning_effort": value}


# Source: llama.cpp tools/server/server-common.cpp at a946eb541a6d3051496bdcc451a0fa85772b8dfd.
_UPSTREAM_REJECTION = {
    "error": {
        "code": 400,
        "type": "invalid_request_error",
        "message": 'reasoning_effort "max" is not supported by the chat template, supported levels: low, medium, high',
    }
}


def test_classifies_literal_llama_cpp_rejection_with_safe_message() -> None:
    error = BadRequestError("provider fallback", response=_response(400), body=_UPSTREAM_REJECTION)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", request_payload=_request())

    exc = exc_info.value
    assert exc.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc.message == 'Reasoning effort "max" is not supported by this model. Supported levels: low, medium, high.'
    assert exc.context == {}


def test_reasoning_effort_classification_precedes_model_fallback() -> None:
    body = {
        "type": "invalid_request_error",
        "message": 'reasoning_effort "model" is not supported by the chat template, supported levels: low',
    }
    error = BadRequestError(str(body["message"]), response=_response(400), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", request_payload=_request("model"))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.parametrize(
    ("status_code", "body", "request_payload"),
    [
        (400, _UPSTREAM_REJECTION, {}),
        (400, _UPSTREAM_REJECTION, _request("")),
        (
            400,
            {
                "type": "invalid_request_error",
                "message": 'reasoning_effort "low" is not supported by the chat template, supported levels: high',
            },
            _request(),
        ),
        (
            400,
            {
                "type": "invalid_request_error",
                "message": 'reasoning_effort "max" is not supported by the chat template, supported levels: ',
            },
            _request(),
        ),
        (
            400,
            {
                "type": "invalid_request_error",
                "message": 'reasoning_effort "max" is not supported by the chat template, supported levels: low,, high',
            },
            _request(),
        ),
        (
            400,
            {
                "type": "api_error",
                "message": 'reasoning_effort "max" is not supported by the chat template, supported levels: low',
            },
            _request(),
        ),
        (400, {"type": "invalid_request_error", "message": 42}, _request()),
        (
            422,
            {
                "type": "invalid_request_error",
                "message": 'reasoning_effort "max" is not supported by the chat template, supported levels: low',
            },
            _request(),
        ),
    ],
)
def test_unproven_reasoning_rejection_keeps_generic_error(
    status_code: int,
    body: dict[str, object],
    request_payload: dict[str, object],
) -> None:
    error = BadRequestError(str(body.get("message", "provider fallback")), response=_response(status_code), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", request_payload=request_payload)

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR


@pytest.mark.parametrize(
    ("supported_levels", "expected_code"),
    [
        ("a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p", ValidationErrorCode.FIELD_INVALID),
        ("a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q", ExternalApiErrorCode.OPENAI_ERROR),
        ("12345678901234567890123456789012", ValidationErrorCode.FIELD_INVALID),
        ("123456789012345678901234567890123", ExternalApiErrorCode.OPENAI_ERROR),
        ("low, medium level", ExternalApiErrorCode.OPENAI_ERROR),
        ("low, high\x01", ExternalApiErrorCode.OPENAI_ERROR),
    ],
)
def test_supported_level_bounds_are_enforced(
    supported_levels: str,
    expected_code: ValidationErrorCode | ExternalApiErrorCode,
) -> None:
    body = {
        "type": "invalid_request_error",
        "message": (
            f'reasoning_effort "max" is not supported by the chat template, supported levels: {supported_levels}'
        ),
    }
    error = BadRequestError(str(body["message"]), response=_response(400), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", request_payload=_request())

    assert exc_info.value.error_code == expected_code
