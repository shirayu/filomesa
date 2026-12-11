"""Shared password request schema helpers."""

from typing import TypeGuard

from pydantic.config import JsonDict, JsonValue

from filomesa.domain.constants import PasswordValidationSettings


def _is_string_schema_branch(value: JsonValue) -> TypeGuard[JsonDict]:
    return isinstance(value, dict) and value.get("type") == "string"


def add_password_pattern_to_string_schema(schema: JsonDict) -> None:
    """Attach the password pattern to the string branch of nullable SecretStr schemas."""
    pattern = PasswordValidationSettings.COMPLEXITY_PATTERN
    any_of = schema.get("anyOf")
    if isinstance(any_of, list):
        for branch in any_of:
            if _is_string_schema_branch(branch):
                branch["pattern"] = pattern
                return
    schema["pattern"] = pattern
