"""Generic recursive JSON value type aliases."""

from __future__ import annotations

type JsonPrimitive = str | int | float | bool | None
type JsonValue = JsonPrimitive | JsonObject | list[JsonValue]
type JsonObject = dict[str, JsonValue]

__all__ = [
    "JsonObject",
    "JsonPrimitive",
    "JsonValue",
]
