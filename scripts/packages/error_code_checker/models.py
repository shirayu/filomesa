"""Data models for error code checking."""

from typing import Any

from pydantic import BaseModel, ConfigDict


class _MappingScriptModel(BaseModel):
    """Provide dict-like access required by existing tests."""

    model_config = ConfigDict(frozen=True)

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and hasattr(self, key)


class ErrorCodeValue(_MappingScriptModel):
    """Error code definition extracted from CategorizedErrorCode."""

    name: str
    value: str
    line: int


class ErrorCodePrefixViolation(_MappingScriptModel):
    """Details about CategorizedErrorCode prefix mismatches."""

    class_name: str
    expected_prefix: str
    category_value: str
    inconsistent_values: list[ErrorCodeValue]
