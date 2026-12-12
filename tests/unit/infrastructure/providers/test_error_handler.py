"""Tests for OpenAI error handling conversion."""

import httpx2
import pytest
from openai import APIConnectionError, APIError, APITimeoutError, BadRequestError, NotFoundError, RateLimitError

from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.providers.error_handler import OpenAIErrorHandler, _log_converted_error


def _response(status_code: int) -> httpx2.Response:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    return httpx2.Response(status_code, request=request)


def _image_request_payload() -> dict[str, object]:
    return {
        "model": "vision-model",
        "messages": [
            {
                "role": "user",
                "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,fixture"}}],
            }
        ],
    }


def test_handle_api_error_rate_limit() -> None:
    error = RateLimitError("rate limit", response=_response(429), body=None)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "list models")

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_RATE_LIMIT


def test_handle_api_error_rate_limit_structured() -> None:
    body = {"type": "rate_limit_error", "code": "rate_limit_exceeded"}
    error = RateLimitError("rate limit", response=_response(429), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "list models")

    exc = exc_info.value
    assert exc.message == "rate limit"
    assert exc.context["status_code"] == 429
    assert exc.context["error_type"] == "rate_limit_error"
    assert exc.context["provider_code"] == "rate_limit_exceeded"


def test_handle_api_error_timeout() -> None:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    error = APITimeoutError(request)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_TIMEOUT


def test_handle_api_error_connection_maps_to_model_unavailable() -> None:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    error = APIConnectionError(request=request)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ChatErrorCode.MODEL_UNAVAILABLE
    assert exc.message == "The requested model is currently unavailable."


def test_handle_api_error_model_not_found_404() -> None:
    error = NotFoundError("model not found", response=_response(404), body="model not found")

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ChatErrorCode.MODEL_UNAVAILABLE
    assert exc.message == "model not found"
    assert exc.context == {"status_code": 404}
    assert "authorization" not in exc.context
    assert "request" not in exc.context
    assert "stack" not in exc.context


def test_handle_api_error_bad_request_with_model_word_is_generic() -> None:
    body = {"error": "Invalid model: x"}
    error = BadRequestError("Invalid model: x", response=_response(400), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc.message == "Invalid model: x"
    assert exc.context == {"status_code": 400}


def test_handle_api_error_bad_request_structured() -> None:
    body = {"type": "invalid_request_error", "code": 400, "message": "System message must be at the beginning."}
    error = BadRequestError("System message must be at the beginning.", response=_response(400), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc.message == "System message must be at the beginning."
    assert exc.context["status_code"] == 400
    assert exc.context["error_type"] == "invalid_request_error"
    # message must not be a Python dict repr string
    assert exc.message is not None
    assert not exc.message.startswith("Error code:")
    assert "provider_code" not in exc.context


def test_handle_api_error_bad_request_nested_error_body_normalizes_message_and_deduplicates_code() -> None:
    body = {
        "error": {
            "code": 400,
            "message": "Unable to generate parser ... System message must be at the beginning.",
            "type": "invalid_request_error",
        }
    }
    error = BadRequestError(
        "Error code: 400 - {'error': {'code': 400, 'message': 'Unable to generate parser ...'}}",
        response=_response(400),
        body=body,
    )

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc.message == "Unable to generate parser ... System message must be at the beginning."
    assert exc.context == {"status_code": 400, "error_type": "invalid_request_error"}


def test_handle_api_error_bad_request_generic() -> None:
    error = BadRequestError("Invalid payload", response=_response(400), body=None)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "exceed_context_size_error", "message": "prompt is too long"},
        {"code": "context_length_exceeded", "message": "maximum context length is 8192"},
        {"type": "BadRequestError", "code": 400, "message": "maximum context length exceeded"},
    ],
)
def test_handle_api_error_classifies_context_size_payloads(payload: dict[str, object]) -> None:
    error = BadRequestError(str(payload["message"]), response=_response(400), body=payload)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert exc.message == payload["message"]
    assert exc.context["status_code"] == 400


def _llama_cpp_overflow_body(**overrides: object) -> dict[str, object]:
    # Shape written by llama.cpp server_task_result_error::to_json for exceed_context_size_error.
    error: dict[str, object] = {
        "code": 400,
        "message": "request (5120 tokens) exceeds the available context size (4096 tokens)",
        "type": "exceed_context_size_error",
        "n_prompt_tokens": 5120,
        "n_ctx": 4096,
    }
    error.update(overrides)
    return {"error": error}


def _raise_context_overflow(body: dict[str, object]) -> AppException:
    error = BadRequestError("overflow", response=_response(400), body=body)
    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")
    return exc_info.value


def test_llama_cpp_context_overflow_exposes_prompt_length_and_context_limit() -> None:
    exc = _raise_context_overflow(_llama_cpp_overflow_body())

    assert exc.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert exc.context == {
        "status_code": 400,
        "error_type": "exceed_context_size_error",
        "prompt_length": 5120,
        "context_limit": 4096,
    }


@pytest.mark.parametrize("invalid", ["5120", 5120.0, 0, -1, True, None])
@pytest.mark.parametrize("field", ["n_prompt_tokens", "n_ctx"])
def test_llama_cpp_context_overflow_omits_both_numbers_when_one_is_invalid(field: str, invalid: object) -> None:
    exc = _raise_context_overflow(_llama_cpp_overflow_body(**{field: invalid}))

    assert exc.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert "prompt_length" not in exc.context
    assert "context_limit" not in exc.context


@pytest.mark.parametrize("missing", ["n_prompt_tokens", "n_ctx"])
def test_llama_cpp_context_overflow_omits_both_numbers_when_one_is_missing(missing: str) -> None:
    body = _llama_cpp_overflow_body()
    nested = body["error"]
    assert isinstance(nested, dict)
    del nested[missing]

    exc = _raise_context_overflow(body)

    assert exc.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert "prompt_length" not in exc.context
    assert "context_limit" not in exc.context


@pytest.mark.parametrize(
    "error",
    [
        {"code": "context_length_exceeded", "message": "maximum context length is 8192"},
        {"type": "BadRequestError", "code": 400, "message": "maximum context length exceeded"},
    ],
)
def test_non_llama_cpp_context_overflow_never_exposes_numbers(error: dict[str, object]) -> None:
    exc = _raise_context_overflow({"error": {**error, "n_prompt_tokens": 5120, "n_ctx": 4096}})

    assert exc.error_code == ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    assert "prompt_length" not in exc.context
    assert "context_limit" not in exc.context


@pytest.mark.parametrize(
    ("status_code", "payload"),
    [
        (400, {"message": "maximum context length exceeded", "type": "invalid_request_error", "code": 400}),
        (400, {"message": "context length exceeded"}),
        (413, {"message": "maximum context length exceeded", "type": "BadRequestError", "code": 400}),
        (400, {"message": "maximum context length exceeded", "type": "BadRequestError", "code": 422}),
    ],
)
def test_handle_api_error_rejects_unapproved_context_size_shapes(status_code: int, payload: dict[str, object]) -> None:
    error = BadRequestError(str(payload["message"]), response=_response(status_code), body=payload)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    assert exc_info.value.error_code != ChatErrorCode.CONTEXT_SIZE_EXCEEDED


def test_handle_api_error_classifies_known_image_rejection_at_adapter_boundary() -> None:
    body = {
        "message": "image input is not supported by this model",
        "type": "invalid_request_error",
        "code": None,
        "status": 400,
    }
    error = BadRequestError("provider fallback", response=_response(400), body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", request_payload=_image_request_payload())

    exc = exc_info.value
    assert exc.error_code == "error.validation.fieldInvalid"
    assert exc.message == "This model or current settings do not accept image inputs."
    assert exc.context == {}
    assert "provider" not in exc.message.lower()
    assert "image input is not supported by this model" not in exc.message


@pytest.mark.parametrize(
    ("payload", "request_payload"),
    [
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
                "status": 400,
            },
            {"model": "vision-model", "messages": "not-a-list"},
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
                "status": 400,
            },
            {"model": "vision-model", "messages": ["not-a-message"]},
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
                "status": 400,
            },
            {
                "model": "vision-model",
                "messages": [{"role": "user", "content": ["not-a-content-part"]}],
            },
        ),
        (
            None,
            _image_request_payload(),
        ),
        (
            {"message": 400, "type": "invalid_request_error", "code": None, "status": 400},
            _image_request_payload(),
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": {},
                "status": 400,
            },
            _image_request_payload(),
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
                "status": 400,
            },
            {"model": "text-model", "messages": [{"role": "user", "content": "hello"}]},
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
                "status": 422,
            },
            _image_request_payload(),
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "server_error",
                "code": None,
                "status": 400,
            },
            _image_request_payload(),
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": "other_error",
                "status": 400,
            },
            _image_request_payload(),
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "status": 400,
            },
            _image_request_payload(),
        ),
        (
            {
                "message": "image input is not supported by this model",
                "type": "invalid_request_error",
                "code": None,
            },
            _image_request_payload(),
        ),
        (
            {
                "error": {
                    "message": "image input is not supported by this model",
                    "type": "invalid_request_error",
                }
            },
            _image_request_payload(),
        ),
        (
            {"message": "invalid parameter temperature", "type": "invalid_request_error", "code": None, "status": 400},
            _image_request_payload(),
        ),
    ],
)
def test_handle_api_error_does_not_classify_negative_image_rejection_matrix(
    payload: dict[str, object] | None, request_payload: dict[str, object]
) -> None:
    error = BadRequestError("provider fallback", response=_response(400), body=payload)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat", request_payload=request_payload)

    assert exc_info.value.error_code != "error.validation.fieldInvalid"


def test_handle_api_error_api_error() -> None:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    error = APIError("boom", request=request, body=None)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    assert exc_info.value.error_code == ExternalApiErrorCode.OPENAI_ERROR


def test_handle_api_error_api_error_no_str_repr() -> None:
    """message must not contain Python dict repr from str(e)."""
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    body = {"type": "server_error", "code": None}
    error = APIError("something went wrong", request=request, body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.message == "something went wrong"
    assert not exc.message.startswith("Error code:")


def test_handle_api_error_api_error_ignores_empty_nested_type_and_non_scalar_code() -> None:
    request = httpx2.Request("POST", "https://example.com/v1/chat/completions")
    body = {"error": {"message": "bad payload", "type": "", "code": {"raw": 1}}}
    error = APIError("bad payload", request=request, body=body)

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "complete chat")

    exc = exc_info.value
    assert exc.error_code == ExternalApiErrorCode.OPENAI_ERROR
    assert exc.context == {"status_code": None}


def test_handle_api_error_fallback() -> None:
    error = RuntimeError("unexpected")

    with pytest.raises(AppException) as exc_info:
        OpenAIErrorHandler.handle_api_error(error, "special op")

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Failed to special op"


def test_log_converted_error_includes_message_and_traceback(caplog: pytest.LogCaptureFixture) -> None:
    error = AppException(ServerErrorCode.INTERNAL_ERROR, "boom detail")

    with caplog.at_level("ERROR"):
        _log_converted_error("Error in operation", error)

    record = caplog.records[-1]
    assert getattr(record, "error_message", None) == "boom detail"
    assert not hasattr(record, "message") or record.message == record.getMessage()


def test_log_converted_error_without_message_omits_error_message_field(caplog: pytest.LogCaptureFixture) -> None:
    error = AppException(ServerErrorCode.INTERNAL_ERROR)

    with caplog.at_level("ERROR"):
        _log_converted_error("Error in operation", error)

    record = caplog.records[-1]
    assert not hasattr(record, "error_message")
