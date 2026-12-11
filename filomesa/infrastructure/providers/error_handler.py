"""Error handling utilities for OpenAI-compatible providers."""

from collections.abc import Mapping
from typing import NoReturn

from openai import APIConnectionError, APIError, APITimeoutError, BadRequestError, NotFoundError, RateLimitError
from pydantic import BaseModel, ConfigDict, TypeAdapter

from filomesa.domain.errors.codes import (
    ChatErrorCode,
    ExternalApiErrorCode,
    ServerErrorCode,
    ValidationErrorCode,
)
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.error_context import (
    ensure_current_error_runtime_context,
    get_current_error_occurrence_context,
)
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.providers.openai_error_payload import (
    api_error_context,
    context_size_diagnostics,
    extract_openai_error_payload,
    is_inference_paused_rejection,
    reasoning_effort_rejection_message,
)

logger = get_logger(__name__)
_ERROR_PAYLOAD_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])
_OBJECT_LIST_ADAPTER: TypeAdapter[list[object]] = TypeAdapter(list[object])

IMAGE_INPUT_REJECTION_MESSAGE = "This model or current settings do not accept image inputs."
MODEL_UNAVAILABLE_MESSAGE = "The requested model is currently unavailable."
INFERENCE_PAUSED_MESSAGE = "Inference is paused on the upstream provider."


def _log_converted_error(message: str, error: AppException) -> None:
    """Log safe error metadata, including the active occurrence when available."""
    ensure_current_error_runtime_context()
    payload = error.to_log_payload(get_current_error_occurrence_context())
    if (error_message := payload.pop("message", None)) is not None:
        payload["error_message"] = error_message
    logger.error(message, extra=payload, exc_info=error.__cause__ or error)


class _KnownImageRejection(BaseModel):
    """One independently approved upstream payload shape for image rejection."""

    model_config = ConfigDict(frozen=True)

    message: str
    type: str
    code: str | int | None
    status: int


_KNOWN_IMAGE_REJECTIONS = (
    _KnownImageRejection(
        message="image input is not supported by this model",
        type="invalid_request_error",
        code=None,
        status=400,
    ),
    _KnownImageRejection(
        message="This model does not support image inputs.",
        type="invalid_request_error",
        code=None,
        status=400,
    ),
    _KnownImageRejection(
        message="This model does not support vision inputs.",
        type="invalid_request_error",
        code=None,
        status=400,
    ),
    _KnownImageRejection(
        message="llama.cpp: mmproj model not loaded",
        type="invalid_request_error",
        code=None,
        status=400,
    ),
)


def _extract_openai_message(error: APIError) -> str:
    payload = extract_openai_error_payload(error)
    if payload is not None:
        message = payload.get("message")
        if isinstance(message, str) and message:
            return message

    return error.message


def _as_object_mapping(value: object) -> dict[str, object] | None:
    if not isinstance(value, Mapping):
        return None
    return _ERROR_PAYLOAD_ADAPTER.validate_python(value)


def _content_part_contains_image(content_part: object) -> bool:
    content_mapping = _as_object_mapping(content_part)
    return bool(
        content_mapping is not None
        and content_mapping.get("type") == "image_url"
        and isinstance(content_mapping.get("image_url"), Mapping)
    )


def _message_contains_image(message: object) -> bool:
    message_mapping = _as_object_mapping(message)
    if message_mapping is None:
        return False
    content = message_mapping.get("content")
    if not isinstance(content, list):
        return False
    content_parts = _OBJECT_LIST_ADAPTER.validate_python(content)
    return any(_content_part_contains_image(part) for part in content_parts)


def _request_contains_image_input(request_payload: Mapping[str, object] | None) -> bool:
    if request_payload is None:
        return False
    messages = request_payload.get("messages")
    if not isinstance(messages, list):
        return False
    message_values = _OBJECT_LIST_ADAPTER.validate_python(messages)
    return any(_message_contains_image(message) for message in message_values)


def _is_known_image_rejection(error: BadRequestError, request_payload: Mapping[str, object] | None) -> bool:
    if not _request_contains_image_input(request_payload):
        return False

    payload = extract_openai_error_payload(error)
    if payload is None:
        return False

    required_fields = {"message", "type", "code", "status"}
    if not required_fields.issubset(payload):
        return False

    message = payload["message"]
    error_type = payload["type"]
    code = payload["code"]
    status = payload["status"]
    if not isinstance(message, str) or not isinstance(error_type, str) or type(status) is not int:
        return False
    if code is not None and type(code) not in (str, int):
        return False

    normalized_message = message.strip().casefold()
    return any(
        normalized_message == expected.message.casefold()
        and error_type == expected.type
        and code == expected.code
        and status == expected.status
        for expected in _KNOWN_IMAGE_REJECTIONS
    )


def _is_context_size_exceeded(error: BadRequestError) -> bool:
    """Recognize only the approved provider payloads for context overflow."""
    if getattr(error, "status_code", None) != 400:
        return False

    payload = extract_openai_error_payload(error)
    if payload is None:
        return False

    error_type = payload.get("type")
    provider_code = payload.get("code")
    if error_type == "exceed_context_size_error":
        return True
    if provider_code == "context_length_exceeded":
        return True

    message = payload.get("message")
    return (
        error_type == "BadRequestError"
        and provider_code == 400
        and isinstance(message, str)
        and "maximum context length" in message.casefold()
    )


def _handle_bad_request(
    error: BadRequestError,
    request_payload: Mapping[str, object] | None,
) -> NoReturn:
    message = _extract_openai_message(error)
    if _is_known_image_rejection(error, request_payload):
        app_error = AppException(ValidationErrorCode.FIELD_INVALID, IMAGE_INPUT_REJECTION_MESSAGE)
        _log_converted_error("OpenAI-compatible API rejected image input", app_error)
        raise app_error from error

    reasoning_message = reasoning_effort_rejection_message(error, request_payload)
    if reasoning_message is not None:
        app_error = AppException(ValidationErrorCode.FIELD_INVALID, reasoning_message)
        _log_converted_error("OpenAI-compatible API rejected reasoning effort", app_error)
        raise app_error from error

    if _is_context_size_exceeded(error):
        app_error = AppException(
            ChatErrorCode.CONTEXT_SIZE_EXCEEDED,
            message,
            context={**api_error_context(error), **context_size_diagnostics(error)},
        )
        _log_converted_error("OpenAI-compatible API context size exceeded", app_error)
        raise app_error from error

    app_error = AppException(
        ExternalApiErrorCode.OPENAI_ERROR,
        message,
        context=api_error_context(error),
    )
    _log_converted_error("Bad request to OpenAI-compatible API", app_error)
    raise app_error from error


class OpenAIErrorHandler:
    """Handles error conversion from OpenAI SDK to domain exceptions."""

    @staticmethod
    def handle_api_error(
        e: Exception,
        operation: str = "operation",
        *,
        request_payload: Mapping[str, object] | None = None,
        inference_paused: bool = False,
    ) -> NoReturn:
        """Convert OpenAI SDK exceptions to domain AppExceptions.

        ``inference_paused`` is the caller's observed pause for the requested local
        model; a 503 is attributed to the pause only when it is true.
        """
        if isinstance(e, RateLimitError):
            message = _extract_openai_message(e)
            app_error = AppException(
                ExternalApiErrorCode.OPENAI_RATE_LIMIT,
                message,
                context=api_error_context(e),
            )
            _log_converted_error("OpenAI-compatible API rate limit exceeded", app_error)
            raise app_error from e

        if isinstance(e, APITimeoutError):
            app_error = AppException(ExternalApiErrorCode.OPENAI_TIMEOUT, e.message)
            _log_converted_error("OpenAI-compatible API timeout", app_error)
            raise app_error from e

        if isinstance(e, APIConnectionError):
            app_error = AppException(ChatErrorCode.MODEL_UNAVAILABLE, MODEL_UNAVAILABLE_MESSAGE)
            _log_converted_error("OpenAI-compatible model connection failed", app_error)
            raise app_error from e

        if isinstance(e, BadRequestError):
            _handle_bad_request(e, request_payload)

        if isinstance(e, NotFoundError) and getattr(e, "status_code", None) == 404:
            message = _extract_openai_message(e)
            app_error = AppException(
                ChatErrorCode.MODEL_UNAVAILABLE,
                message,
                context=api_error_context(e),
            )
            _log_converted_error("OpenAI-compatible resource not found", app_error)
            raise app_error from e

        if isinstance(e, APIError):
            message = _extract_openai_message(e)
            if inference_paused and is_inference_paused_rejection(e):
                app_error = AppException(
                    ChatErrorCode.INFERENCE_PAUSED,
                    INFERENCE_PAUSED_MESSAGE,
                    context=api_error_context(e),
                )
                _log_converted_error("OpenAI-compatible upstream inference is paused", app_error)
                raise app_error from e
            app_error = AppException(
                ExternalApiErrorCode.OPENAI_ERROR,
                message,
                context=api_error_context(e),
            )
            _log_converted_error("OpenAI-compatible API error", app_error)
            raise app_error from e

        # Generic error fallback
        app_error = AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"Failed to {operation}",
        )
        _log_converted_error(f"Error in {operation}", app_error)
        raise app_error from e
