"""Model-reference conversion at presentation boundaries."""

from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier


def parse_model_identifier(value: str, *, field_name: str) -> ModelIdentifier:
    """Parse a model reference and normalize validation failures."""
    try:
        return ModelIdentifier.parse(value)
    except ValidationError as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "Invalid model reference",
            context={"field": field_name},
        ) from exc


__all__ = ["parse_model_identifier"]
