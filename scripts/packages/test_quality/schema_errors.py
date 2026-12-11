"""Helpers for reporting structured schema validation errors."""

from typing import cast


def error_location(error: object) -> str:
    if not isinstance(error, dict):
        return "<unknown>"
    error_map = cast(dict[object, object], error)
    location = error_map.get("loc", ())
    if not isinstance(location, tuple):
        return "<unknown>"
    return ".".join(str(part) for part in cast(tuple[object, ...], location))
