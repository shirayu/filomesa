"""Shared WhenFieldSpec value types for workflow `when` field metadata."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class WhenFieldValueType(StrEnum):
    """Supported value types for trigger event fields used by `when` editors."""

    STRING = "string"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"
    ARRAY = "array"
    STRING_OR_NULL = "string|null"
    NUMBER_OR_NULL = "number|null"
    BOOLEAN_OR_NULL = "boolean|null"
    OBJECT_OR_NULL = "object|null"
    ARRAY_OR_NULL = "array|null"


class WhenFieldSpecModel(BaseModel):
    """Trigger-scoped `when` field metadata for frontend editors."""

    model_config = ConfigDict(frozen=True)

    path: str
    value_type: WhenFieldValueType
    enum_values: tuple[str, ...] | None = None


def field_spec(
    path: str,
    value_type: WhenFieldValueType,
    *,
    enum_values: tuple[str, ...] | None = None,
) -> WhenFieldSpecModel:
    return WhenFieldSpecModel(path=path, value_type=value_type, enum_values=enum_values)


def field_specs(*specs: tuple[str, WhenFieldValueType, tuple[str, ...] | None]) -> tuple[WhenFieldSpecModel, ...]:
    return tuple(field_spec(path, value_type, enum_values=enum_values) for path, value_type, enum_values in specs)
