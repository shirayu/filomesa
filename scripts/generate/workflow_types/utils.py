from __future__ import annotations

from collections.abc import Mapping
from typing import cast

type JsonLike = str | int | float | bool | None | dict[str, JsonLike] | list[JsonLike]


def replace_defs_ref(value: JsonLike) -> JsonLike:
    if isinstance(value, str):
        return value.replace("#/$defs/", "#/components/schemas/")
    if isinstance(value, list):
        return [replace_defs_ref(item) for item in value]
    if isinstance(value, Mapping):
        converted: dict[str, JsonLike] = {}
        for raw_key, raw_item in value.items():
            converted[raw_key] = replace_defs_ref(cast(JsonLike, raw_item))
        return converted
    return value
