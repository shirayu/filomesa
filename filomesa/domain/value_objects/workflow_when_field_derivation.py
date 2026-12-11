"""Auto-derive WhenFieldSpec entries from Pydantic chat/stream payload model annotations.

Keeps the wire `when` contract mechanically in sync with the chat/stream payload
models instead of relying on a hand-maintained duplicate.
"""

from __future__ import annotations

import typing
import uuid
from enum import StrEnum

from pydantic import BaseModel
from pydantic.fields import FieldInfo

from filomesa.domain.value_objects.workflow_when_field_spec import WhenFieldSpecModel, WhenFieldValueType, field_spec

_SCALAR_VALUE_TYPES: dict[type, WhenFieldValueType] = {
    str: WhenFieldValueType.STRING,
    uuid.UUID: WhenFieldValueType.STRING,
    int: WhenFieldValueType.NUMBER,
    float: WhenFieldValueType.NUMBER,
    bool: WhenFieldValueType.BOOLEAN,
}
_OR_NULL_VALUE_TYPES: dict[WhenFieldValueType, WhenFieldValueType] = {
    WhenFieldValueType.STRING: WhenFieldValueType.STRING_OR_NULL,
    WhenFieldValueType.NUMBER: WhenFieldValueType.NUMBER_OR_NULL,
    WhenFieldValueType.BOOLEAN: WhenFieldValueType.BOOLEAN_OR_NULL,
    WhenFieldValueType.OBJECT: WhenFieldValueType.OBJECT_OR_NULL,
    WhenFieldValueType.ARRAY: WhenFieldValueType.ARRAY_OR_NULL,
}


def _unwrap_annotation(annotation: object) -> tuple[object, bool]:
    """Strip Annotated[...]/Optional[...]/`type` alias wrappers, reporting nullability."""
    is_optional = False
    current = annotation
    while True:
        if isinstance(current, typing.TypeAliasType):
            current = current.__value__
            continue
        origin = typing.get_origin(current)
        if origin is typing.Annotated:
            current = typing.get_args(current)[0]
            continue
        if origin is typing.Union:
            args = [a for a in typing.get_args(current) if a is not type(None)]
            if len(args) != 1:
                msg = f"unsupported union shape for when-field auto-derivation: {annotation!r}"
                raise TypeError(msg)
            is_optional = True
            current = args[0]
            continue
        return current, is_optional


def _derive_value_type(annotation: object) -> WhenFieldValueType:
    unwrapped, is_optional = _unwrap_annotation(annotation)
    origin = typing.get_origin(unwrapped)
    if isinstance(unwrapped, type) and issubclass(unwrapped, StrEnum):
        base = WhenFieldValueType.STRING
    elif origin in (list, tuple):
        base = WhenFieldValueType.ARRAY
    elif origin is dict:
        base = WhenFieldValueType.OBJECT
    elif unwrapped in _SCALAR_VALUE_TYPES:
        base = _SCALAR_VALUE_TYPES[unwrapped]
    else:
        msg = f"unsupported annotation for when-field auto-derivation: {annotation!r}"
        raise TypeError(msg)
    return _OR_NULL_VALUE_TYPES[base] if is_optional else base


def _derive_enum_values(annotation: object) -> tuple[str, ...] | None:
    unwrapped, _ = _unwrap_annotation(annotation)
    if isinstance(unwrapped, type) and issubclass(unwrapped, StrEnum):
        return tuple(item.value for item in unwrapped)
    return None


def field_spec_from_model(model: type[BaseModel], field_name: str, *, path: str) -> WhenFieldSpecModel:
    """Derive a WhenFieldSpecModel from a Pydantic model field's type annotation."""
    field_info: FieldInfo = model.model_fields[field_name]
    value_type = _derive_value_type(field_info.annotation)
    enum_values = _derive_enum_values(field_info.annotation)
    return field_spec(path, value_type, enum_values=enum_values)


def field_specs_from_model(
    model: type[BaseModel], *, path_prefix: str, field_names: tuple[str, ...]
) -> tuple[WhenFieldSpecModel, ...]:
    return tuple(
        field_spec_from_model(model, field_name, path=f"{path_prefix}.{field_name}") for field_name in field_names
    )
