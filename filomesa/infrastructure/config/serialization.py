import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, SecretStr, TypeAdapter

_MAPPING_ADAPTER: TypeAdapter[dict[Any, Any]] = TypeAdapter(dict[Any, Any])
_LIST_ADAPTER: TypeAdapter[list[Any]] = TypeAdapter(list[Any])
_TUPLE_ADAPTER: TypeAdapter[tuple[Any, ...]] = TypeAdapter(tuple[Any, ...])


def _unwrap_secrets(value: Any) -> Any:
    if isinstance(value, SecretStr):
        return value.get_secret_value()
    if isinstance(value, Mapping):
        mapping = _MAPPING_ADAPTER.validate_python(value)
        return {key: _unwrap_secrets(item) for key, item in mapping.items()}
    if isinstance(value, list):
        return [_unwrap_secrets(item) for item in _LIST_ADAPTER.validate_python(value)]
    if isinstance(value, tuple):
        return tuple(_unwrap_secrets(item) for item in _TUPLE_ADAPTER.validate_python(value))
    if isinstance(value, BaseModel):
        return _unwrap_secrets(value.model_dump(mode="python"))
    return value


def dump_json_with_secrets(model: BaseModel) -> str:
    """Serialize a model with SecretStr values unmasked for persistence."""
    data = _unwrap_secrets(model.model_dump(mode="python"))
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"))
