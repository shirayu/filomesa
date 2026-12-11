"""Provider routing and request option value objects."""

from math import isfinite
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    TypeAdapter,
    model_validator,
)

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException

type JsonScalar = StrictStr | StrictInt | StrictFloat | StrictBool | None
type ProviderOptionValue = JsonScalar | list[JsonScalar] | list[dict[str, JsonScalar]]
ProviderOptionKey = Annotated[str, Field(min_length=1)]

_OBJECT_ADAPTER: TypeAdapter[dict[object, object]] = TypeAdapter(dict[object, object])
_LIST_ADAPTER: TypeAdapter[list[object]] = TypeAdapter(list[object])


def _is_empty(value: object) -> bool:
    return value is None or value == "" or value == []


def _normalize_option_value(value: object) -> object:
    if isinstance(value, float) and not isfinite(value):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "provider option numbers must be finite")
    if isinstance(value, list):
        return _normalize_option_list(_LIST_ADAPTER.validate_python(value))
    if isinstance(value, dict):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "provider option objects are only supported as flat list elements",
        )
    return value


def _normalize_option_row(value: object) -> dict[str, object]:
    row = _OBJECT_ADAPTER.validate_python(value)
    normalized: dict[str, object] = {}
    for key, item in row.items():
        if not isinstance(key, str):
            raise AppException(ValidationErrorCode.FIELD_INVALID, "provider option object keys must be strings")
        normalized_item = _normalize_option_value(item)
        if not _is_empty(normalized_item):
            normalized[key] = normalized_item
    return normalized


def _normalize_option_list(values: list[object]) -> list[object]:
    if all(isinstance(item, dict) for item in values):
        rows = [_normalize_option_row(row) for row in values]
        return [row for row in rows if row]
    return [normalized for item in values if not _is_empty(normalized := _normalize_option_value(item))]


class ProviderOptions(BaseModel):
    """Provider routing options (OpenRouter compatible)."""

    model_config = ConfigDict(extra="forbid")

    order: list[str] | None = None
    allow_fallbacks: bool = True
    require_parameters: bool = False


class ChatTemplateKwargs(RootModel[dict[ProviderOptionKey, ProviderOptionValue]]):
    """Closed JSON values keyed by declarations in workflow definitions."""

    model_config = ConfigDict(
        strict=True,
        json_schema_extra={"propertyNames": {"minLength": 1, "pattern": r"\S"}},
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_values(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized: dict[str, object] = {}
        for key, item in _OBJECT_ADAPTER.validate_python(value).items():
            if not isinstance(key, str) or not key.strip():
                raise AppException(ValidationErrorCode.FIELD_INVALID, "provider option keys must be non-empty strings")
            normalized[key] = _normalize_option_value(item)
        return {key: item for key, item in normalized.items() if not _is_empty(item)}


class ProviderRequestOptions(BaseModel):
    """Request-scoped provider-neutral wrapper for declared upstream options."""

    model_config = ConfigDict(extra="forbid")

    chat_template_kwargs: ChatTemplateKwargs


__all__ = ["ChatTemplateKwargs", "ProviderOptions", "ProviderRequestOptions"]
