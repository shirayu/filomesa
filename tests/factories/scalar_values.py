"""Runtime-validated scalar values used by backend tests."""

from __future__ import annotations


def validate_string(value: object) -> str:
    """Validate a string returned by an untyped fixture boundary."""
    if not isinstance(value, str):
        raise TypeError("expected a string")
    return value


__all__ = ["validate_string"]
