"""Allowlisted diagnostics for development error responses and logs."""

from __future__ import annotations

import traceback
from collections.abc import Mapping

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.response import ErrorDebugDetails
from filomesa.domain.value_objects.json_types import JsonValue

_MAX_TEXT_LENGTH = 4000
_MAX_LABEL_LENGTH = 256
_SAFE_LABEL_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_./:- []")
_SAFE_CODE_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-:/")


def _safe_diagnostic_label(value: str | None) -> str | None:
    if not value or len(value) > _MAX_LABEL_LENGTH:
        return None
    if any(character not in _SAFE_LABEL_CHARACTERS for character in value):
        return None
    return value


def _safe_provider_code(value: str | None) -> str | None:
    if not value or len(value) > _MAX_LABEL_LENGTH:
        return None
    if any(character not in _SAFE_CODE_CHARACTERS for character in value):
        return None
    return value


def build_error_debug_details(
    exception: BaseException | object,
    *,
    source_location: str | None = None,
    operation: str | None = None,
    resource_identity: str | None = None,
    stream_phase: str | None = None,
    include_stack: bool = True,
) -> ErrorDebugDetails:
    """Build only the stable allowlist of development diagnostics."""
    context: Mapping[str, JsonValue] = exception.context if isinstance(exception, AppException) else {}
    provider_status = context.get("status_code")
    if type(provider_status) is not int:
        provider_status = None
    provider_code_value = context.get("provider_code")
    provider_code: str | int | None
    if type(provider_code_value) is int:
        provider_code = provider_code_value
    elif isinstance(provider_code_value, str):
        provider_code = _safe_provider_code(provider_code_value)
    else:
        provider_code = None
    validation_errors = context.get("validation_errors")
    validation_path = list(validation_errors) if isinstance(validation_errors, dict) else None
    safe_validation_path = (
        [label for item in validation_path if (label := _safe_diagnostic_label(str(item))) is not None]
        if validation_path
        else None
    )
    exception_message = str(exception) if isinstance(exception, BaseException) else None
    stack = "".join(traceback.format_exception(exception)) if isinstance(exception, BaseException) else None
    return ErrorDebugDetails(
        exception_type=type(exception).__name__,
        message=exception_message[:_MAX_TEXT_LENGTH] if exception_message else None,
        stack=stack[:_MAX_TEXT_LENGTH] if include_stack and stack else None,
        source_location=_safe_diagnostic_label(source_location),
        operation=_safe_diagnostic_label(operation),
        resource_identity=_safe_diagnostic_label(resource_identity),
        provider_status=provider_status,
        provider_code=provider_code,
        validation_path=safe_validation_path,
        stream_phase=_safe_diagnostic_label(stream_phase),
    )
