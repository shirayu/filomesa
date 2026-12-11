import json
from typing import Any, cast

from pydantic import ValidationError

from filomesa.domain.errors.codes import ExternalApiErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli.api_client_types import ErrorEnvelope
from filomesa.presentation.schemas.error import ErrorResponse


def decode_json_object_response(raw_body: str) -> dict[str, Any]:
    """Decode a successful JSON object response."""
    try:
        payload: Any = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Expected JSON object response from server",
        ) from exc

    if not isinstance(payload, dict):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Expected JSON object response from server",
        )
    return cast(dict[str, Any], payload)


def _upgrade_context(error: ErrorResponse) -> dict[str, Any]:
    """Extract runtime contract upgrade identity for CLI-visible context."""
    if not error.upgrade_required:
        return {}
    return {
        "upgrade_required": True,
        "expected_version": None if error.expected_version is None else int(error.expected_version),
    }


def build_http_error(payload: str, status_code: int) -> AppException:
    """Convert an HTTP error payload into AppException."""
    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError:
        return AppException(
            ExternalApiErrorCode.OPENAI_ERROR,
            message=payload,
            context={"status_code": status_code},
        )

    if not isinstance(decoded, dict):
        return AppException(
            ExternalApiErrorCode.OPENAI_ERROR,
            message=payload,
            context={"status_code": status_code},
        )

    try:
        direct_error = ErrorResponse.model_validate(decoded)
    except ValidationError:
        direct_error = None
    if direct_error is not None:
        return AppException(
            direct_error.error_code,
            message=direct_error.detail,
            context={"status_code": status_code, **_upgrade_context(direct_error), **(direct_error.context or {})},
        )

    try:
        envelope = ErrorEnvelope.model_validate(decoded)
    except ValidationError:
        return AppException(
            ExternalApiErrorCode.OPENAI_ERROR,
            message=payload,
            context={"status_code": status_code},
        )

    if isinstance(envelope.detail, ErrorResponse):
        return AppException(
            envelope.detail.error_code,
            message=envelope.detail.detail,
            context={
                "status_code": status_code,
                **_upgrade_context(envelope.detail),
                **(envelope.detail.context or {}),
            },
        )

    if isinstance(envelope.detail, str):
        return AppException(
            ExternalApiErrorCode.OPENAI_ERROR,
            message=envelope.detail,
            context={"status_code": status_code},
        )

    return AppException(
        ExternalApiErrorCode.OPENAI_ERROR,
        message=payload,
        context={"status_code": status_code},
    )
