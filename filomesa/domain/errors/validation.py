"""Helpers for preserving structured Pydantic validation errors."""

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from filomesa.domain.value_objects.json_types import JsonObject, JsonValue

_REQUEST_LOCATION_PREFIXES = frozenset({"body", "query", "path", "header", "cookie"})


class _ValidationErrorSource(Protocol):
    """Minimal errors contract shared by Pydantic and FastAPI validation errors."""

    def errors(self) -> Sequence[Mapping[str, Any]]:
        """Return validation error details."""
        ...  # pragma: no cover - Protocol method has no runtime implementation


def validation_error_context(exc: _ValidationErrorSource) -> JsonObject:
    """Return validation details in the application error context format."""
    field_errors_by_path: dict[str, list[JsonValue]] = {}
    for error in exc.errors():
        location_parts = [str(loc) for loc in error["loc"]]
        location: list[JsonValue] = []
        location.extend(location_parts)
        field_path = ".".join(location_parts)
        if location_parts and location_parts[0] in _REQUEST_LOCATION_PREFIXES:
            field_path = ".".join(location_parts[1:])
        error_detail: JsonObject = {
            "type": str(error["type"]),
            "message": str(error["msg"]),
            "location": location,
        }
        field_errors_by_path.setdefault(field_path, []).append(error_detail)

    details: JsonObject = {}
    for field_path, field_errors in field_errors_by_path.items():
        details[field_path] = field_errors
    return {"validation_errors": details}


__all__ = ["validation_error_context"]
