"""Semantic types for object-storage keys and prefixes."""

from __future__ import annotations

from typing import Any, Self

from pydantic import TypeAdapter
from pydantic_core import core_schema


def _validate_storage_path(value: str) -> str:
    """Validate rules shared by object keys and prefixes."""
    if not value:
        raise ValueError("Storage path must not be empty")
    if value != value.strip():
        raise ValueError("Storage path must not have outer whitespace")
    if any(not 0x20 <= ord(character) <= 0x7E for character in value):
        raise ValueError("Storage path must contain printable ASCII characters only")
    if value.startswith("/"):
        raise ValueError("Storage path must be relative")
    if "\\" in value:
        raise ValueError("Storage path must use '/' separators")

    segments = value.rstrip("/").split("/")
    if any(not segment for segment in segments):
        raise ValueError("Storage path must not contain empty segments")
    if any(segment in {".", ".."} for segment in segments):
        raise ValueError("Storage path must not contain traversal segments")
    return value


class _MediaStoragePath(str):
    """Shared validated string representation for storage paths."""

    @property
    def value(self) -> str:
        """Return the validated storage path."""
        return self[:]

    def to_wire_value(self) -> str:
        """Serialize the path at a wire or SDK boundary."""
        return self[:]

    def __str__(self) -> str:
        """Reject implicit wire serialization."""
        raise TypeError(f"Use to_wire_value() to serialize {type(self).__name__}")

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source_type: type[Any],
        handler: Any,
    ) -> core_schema.CoreSchema:
        """Validate from and serialize to the external string contract."""
        del source_type, handler
        return core_schema.no_info_plain_validator_function(
            cls,
            json_schema_input_schema=core_schema.str_schema(),
            serialization=core_schema.plain_serializer_function_ser_schema(  # spellchecker:disable-line
                cls.to_wire_value,
                return_schema=core_schema.str_schema(),
            ),
        )


class MediaObjectKey(_MediaStoragePath):
    """Validated key for one object in object storage."""

    def __new__(cls, value: str) -> Self:
        if isinstance(value, cls):
            return value
        value = _validate_storage_path(value)
        if value.endswith("/"):
            raise ValueError("Media object key must not end with '/'")
        return super().__new__(cls, value)

    @classmethod
    def parse(cls, value: str) -> Self:
        """Parse an external object key."""
        if isinstance(value, cls):
            return value
        return TypeAdapter(cls).validate_python(value)


class MediaObjectPrefix(_MediaStoragePath):
    """Validated canonical prefix for object-storage operations."""

    def __new__(cls, value: str) -> Self:
        if isinstance(value, cls):
            return value
        value = _validate_storage_path(value)
        if not value.endswith("/") or value.endswith("//"):
            raise ValueError("Media object prefix must end with exactly one '/'")
        return super().__new__(cls, value)

    @classmethod
    def parse(cls, value: str) -> Self:
        """Parse an external object prefix."""
        if isinstance(value, cls):
            return value
        return TypeAdapter(cls).validate_python(value)


__all__ = ["MediaObjectKey", "MediaObjectPrefix"]
