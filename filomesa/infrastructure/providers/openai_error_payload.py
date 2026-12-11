"""Parsing and recognition of OpenAI-compatible upstream error payloads."""

from __future__ import annotations

from collections.abc import Mapping
from unicodedata import category

from openai import APIError, BadRequestError
from pydantic import TypeAdapter

from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.streaming_error import StreamingErrorContextKey

_ERROR_PAYLOAD_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])
_LLAMA_CPP_CONTEXT_OVERFLOW_TYPE = "exceed_context_size_error"
_UPSTREAM_PAUSED_MESSAGE = "all inference is paused"
_REASONING_EFFORT_REJECTION_PREFIX = 'reasoning_effort "'
_REASONING_EFFORT_REJECTION_MIDDLE = '" is not supported by the chat template, supported levels: '


def extract_openai_error_payload(error: APIError) -> Mapping[str, object] | None:
    body = getattr(error, "body", None)
    if not isinstance(body, Mapping):
        return None

    body_mapping: Mapping[str, object] = _ERROR_PAYLOAD_ADAPTER.validate_python(body)
    nested_error = body_mapping.get("error")
    if isinstance(nested_error, Mapping):
        return _ERROR_PAYLOAD_ADAPTER.validate_python(nested_error)

    return body_mapping


def api_error_context(e: APIError) -> JsonObject:
    payload = extract_openai_error_payload(e)
    status_code = getattr(e, "status_code", None)

    error_type = e.type
    provider_code = e.code
    if payload is not None:
        nested_type = payload.get("type")
        if isinstance(nested_type, str) and nested_type:
            error_type = nested_type

        nested_code = payload.get("code")
        if isinstance(nested_code, (str, int, float)):
            provider_code = nested_code

    context: JsonObject = {"status_code": status_code}
    if isinstance(error_type, str) and error_type:
        context["error_type"] = error_type
    if provider_code is not None and provider_code != status_code:
        context["provider_code"] = provider_code
    return context


def context_size_diagnostics(error: APIError) -> JsonObject:
    """Return provider-neutral prompt length and context limit from structured upstream fields.

    Only the llama.cpp ``exceed_context_size_error`` payload is read, through its structured
    ``n_prompt_tokens`` / ``n_ctx`` integer fields; message text is never parsed. Both values must
    be positive integers, otherwise neither is returned.
    """
    payload = extract_openai_error_payload(error)
    if payload is None or payload.get("type") != _LLAMA_CPP_CONTEXT_OVERFLOW_TYPE:
        return {}
    prompt_length = payload.get("n_prompt_tokens")
    context_limit = payload.get("n_ctx")
    if not (
        type(prompt_length) is int and prompt_length > 0 and type(context_limit) is int and context_limit > 0
    ):
        return {}
    return {
        StreamingErrorContextKey.PROMPT_LENGTH.value: prompt_length,
        StreamingErrorContextKey.CONTEXT_LIMIT.value: context_limit,
    }


def is_inference_paused_rejection(error: APIError) -> bool:
    """Recognize the llama-swap pause rejection in its OpenAI-compatible JSON envelope.

    Only the JSON form is recognized: the ``text/plain`` and HTML forms are chosen by
    the client's ``Accept`` header, which this adapter never sets that way, and carry
    no parseable body here. The caller must already hold an observed pause for the
    requested local model; this check only confirms the payload.
    """
    if getattr(error, "status_code", None) != 503:
        return False
    payload = extract_openai_error_payload(error)
    if payload is None:
        return False
    message = payload.get("message")
    return isinstance(message, str) and message.strip().casefold() == _UPSTREAM_PAUSED_MESSAGE


def reasoning_effort_rejection_message(
    error: BadRequestError,
    request_payload: Mapping[str, object] | None,
) -> str | None:
    """Return a safe diagnostic for a confirmed llama.cpp reasoning-effort rejection."""
    requested_value = request_payload.get("reasoning_effort") if request_payload is not None else None
    if getattr(error, "status_code", None) != 400 or not isinstance(requested_value, str) or not requested_value:
        return None

    payload = extract_openai_error_payload(error)
    if payload is None or payload.get("type") != "invalid_request_error":
        return None
    message = payload.get("message")
    if not isinstance(message, str):
        return None

    prefix = f"{_REASONING_EFFORT_REJECTION_PREFIX}{requested_value}{_REASONING_EFFORT_REJECTION_MIDDLE}"
    if not message.startswith(prefix):
        return None

    supported_levels = message[len(prefix) :].split(", ")
    if not 1 <= len(supported_levels) <= 16:
        return None
    if any(
        not level
        or len(level) > 32
        or "," in level
        or any(character.isspace() or category(character) == "Cc" for character in level)
        for level in supported_levels
    ):
        return None

    return (
        f'Reasoning effort "{requested_value}" is not supported by this model. '
        f"Supported levels: {', '.join(supported_levels)}."
    )
