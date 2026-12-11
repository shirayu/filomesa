"""Shared provider-resolution boundary validation for chat use cases."""

from filomesa.domain.value_objects.model_identifier import ModelIdentifier


def validated_model_identifier(value: object) -> ModelIdentifier | None:
    """Return a resolved model identifier only when the boundary value is valid."""
    return value if isinstance(value, ModelIdentifier) else None
