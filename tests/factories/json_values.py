"""Validation-backed JSON value helpers for script test fixtures."""

from __future__ import annotations

from typing import Any, TypeGuard

from pydantic import TypeAdapter

_JSON_OBJECT_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])
_JSON_ARRAY_ADAPTER: TypeAdapter[list[Any]] = TypeAdapter(list[Any])


def validate_json_object(value: object) -> dict[str, Any]:
    """Validate and return a JSON object at a fixture boundary."""
    _JSON_OBJECT_ADAPTER.validate_python(value)
    if not _is_json_object(value):
        raise TypeError("expected a JSON object")
    return value


def validate_json_array(value: object) -> list[Any]:
    """Validate and return a JSON array at a fixture boundary."""
    _JSON_ARRAY_ADAPTER.validate_python(value)
    if not _is_json_array(value):
        raise TypeError("expected a JSON array")
    return value


def _is_json_object(value: object) -> TypeGuard[dict[str, Any]]:
    return isinstance(value, dict)


def _is_json_array(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)


__all__ = ["validate_json_array", "validate_json_object"]
