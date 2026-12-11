"""Validation helpers for provider-neutral chat parameters."""

from typing import Any

from pydantic import TypeAdapter, ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.validation import validation_error_context

_STOP_LIST_ADAPTER: TypeAdapter[list[str]] = TypeAdapter(list[str])
_STOP_VALUE_ADAPTER: TypeAdapter[str | list[str] | None] = TypeAdapter(str | list[str] | None)


def parse_stop_param(raw_params: dict[str, Any]) -> str | list[str] | None:
    """Normalize and validate the supported stop parameter shapes."""
    stop_param_raw = raw_params.pop("stop", None)
    if isinstance(stop_param_raw, (tuple, set)):
        try:
            return _STOP_LIST_ADAPTER.validate_python(stop_param_raw)  # pyright: ignore[reportUnknownArgumentType]  # Runtime adapter validates tuple/set elements.
        except ValidationError as exc:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                str(exc),
                context=validation_error_context(exc),
            ) from exc

    if stop_param_raw is not None and not isinstance(stop_param_raw, (str, list)):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Stop parameter must be string, list, tuple, or set, got: {type(stop_param_raw).__name__}",
        )
    try:
        return _STOP_VALUE_ADAPTER.validate_python(stop_param_raw)
    except ValidationError as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            str(exc),
            context=validation_error_context(exc),
        ) from exc
