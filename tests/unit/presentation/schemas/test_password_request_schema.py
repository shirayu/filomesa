"""Tests for the shared password JSON schema pattern helper."""

from pydantic.config import JsonDict

from filomesa.domain.constants import PasswordValidationSettings
from filomesa.presentation.schemas.requests.password import add_password_pattern_to_string_schema


def test_attaches_pattern_to_string_branch_of_anyof_schema() -> None:
    schema: JsonDict = {"anyOf": [{"type": "string"}, {"type": "null"}]}

    add_password_pattern_to_string_schema(schema)

    any_of = schema["anyOf"]
    assert isinstance(any_of, list)
    string_branch, null_branch = any_of
    assert isinstance(string_branch, dict)
    assert isinstance(null_branch, dict)
    assert string_branch["pattern"] == PasswordValidationSettings.COMPLEXITY_PATTERN
    assert "pattern" not in null_branch
    assert "pattern" not in schema


def test_falls_back_to_top_level_pattern_when_no_string_branch_matches() -> None:
    schema: JsonDict = {"anyOf": [{"type": "null"}, {"type": "integer"}]}

    add_password_pattern_to_string_schema(schema)

    any_of = schema["anyOf"]
    assert isinstance(any_of, list)
    null_branch, integer_branch = any_of
    assert isinstance(null_branch, dict)
    assert isinstance(integer_branch, dict)
    assert schema["pattern"] == PasswordValidationSettings.COMPLEXITY_PATTERN
    assert "pattern" not in null_branch
    assert "pattern" not in integer_branch


def test_falls_back_to_top_level_pattern_when_anyof_missing() -> None:
    schema: JsonDict = {"type": "string"}

    add_password_pattern_to_string_schema(schema)

    assert schema["pattern"] == PasswordValidationSettings.COMPLEXITY_PATTERN
