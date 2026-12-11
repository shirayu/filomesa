"""Parsing helpers for request-scoped provider options."""

from typing import Any

from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.validation import validation_error_context as validation_context
from filomesa.domain.value_objects.provider_options import ProviderOptions, ProviderRequestOptions


def parse_provider_options(raw_params: dict[str, Any]) -> ProviderOptions | None:
    value = raw_params.pop("provider_options", None)
    if value is None:
        return None
    if isinstance(value, ProviderOptions):
        return value
    if isinstance(value, dict):
        try:
            return ProviderOptions.model_validate(value)
        except ValidationError as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc), context=validation_context(exc)) from exc
    raise AppException(
        ValidationErrorCode.FIELD_INVALID, f"Unsupported provider_options payload type: {type(value).__name__}"
    )


def parse_provider_request_options(raw_params: dict[str, Any]) -> ProviderRequestOptions | None:
    value = raw_params.pop("provider_request_options", None)
    if value is None:
        return None
    if isinstance(value, ProviderRequestOptions):
        return value
    if isinstance(value, dict):
        try:
            return ProviderRequestOptions.model_validate(value)
        except (ValidationError, AppException) as exc:
            if isinstance(exc, AppException):
                raise
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc), context=validation_context(exc)) from exc
    raise AppException(ValidationErrorCode.FIELD_INVALID, "provider_request_options must be an object")
