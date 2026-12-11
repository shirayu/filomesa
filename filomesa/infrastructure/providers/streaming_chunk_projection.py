"""Project OpenAI SDK chunks onto the closed internal provider event contract."""

from __future__ import annotations

from typing import Any, TypeGuard, get_args, get_origin

from pydantic import BaseModel

from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)

_MAX_UNKNOWN_FIELDS_PER_STREAM = 20
_INTERNAL_FIELD_NAMES = {"kind", "pending_content", "upstream_id"}


class UnknownProviderChunkFields:
    """Collect a bounded, de-duplicated set of unknown paths for one stream."""

    def __init__(self) -> None:
        self._paths: set[str] = set()

    def observe(self, path: str) -> None:
        if len(self._paths) < _MAX_UNKNOWN_FIELDS_PER_STREAM:
            self._paths.add(path)

    def log(self) -> None:
        if self._paths:
            logger.warning("Ignoring unknown provider chunk fields: %s", ", ".join(sorted(self._paths)))


def project_provider_chunk(data: dict[str, Any], unknown_fields: UnknownProviderChunkFields) -> dict[str, Any]:
    """Keep fields declared by the event model, recursively filtering closed model layers."""
    return _project_model(data, ProviderChunkEvent, "", unknown_fields)


def _project_model(
    data: dict[Any, Any],
    model_type: type[BaseModel],
    parent_path: str,
    unknown_fields: UnknownProviderChunkFields,
) -> dict[str, Any]:
    fields_by_wire_name = {
        field.alias or name: field
        for name, field in model_type.model_fields.items()
        if (field.alias or name) not in _INTERNAL_FIELD_NAMES
    }
    projected: dict[str, Any] = {}
    for name, value in data.items():
        path = f"{parent_path}.{name}" if parent_path else name
        field = fields_by_wire_name.get(name)
        if field is None:
            unknown_fields.observe(path)
            continue

        nested_model = _nested_model_type(field.annotation)
        if nested_model is not None:
            projected[name] = _project_value(value, nested_model, path, unknown_fields)
        else:
            projected[name] = value
    return projected


def _project_value(
    value: object,
    model_type: type[BaseModel],
    path: str,
    unknown_fields: UnknownProviderChunkFields,
) -> object:
    if _is_object_dict(value):
        return _project_model(value, model_type, path, unknown_fields)
    if _is_object_list(value):
        return [_project_value(item, model_type, f"{path}[]", unknown_fields) for item in value]
    return value


def _is_object_dict(value: object) -> TypeGuard[dict[Any, Any]]:
    return isinstance(value, dict)


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _nested_model_type(annotation: Any) -> type[BaseModel] | None:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    for argument in get_args(annotation):
        if get_origin(argument) is not None:
            nested = _nested_model_type(argument)
            if nested is not None:
                return nested
        elif isinstance(argument, type) and issubclass(argument, BaseModel):
            return argument
    return None
