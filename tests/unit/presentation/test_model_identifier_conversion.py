"""Tests for presentation model-reference conversion."""

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.model_identifier import parse_model_identifier


def test_parse_model_identifier_returns_value_object() -> None:
    """Valid input is converted without changing its wire value."""
    identifier = parse_model_identifier("openai/gpt-4o", field_name="model")

    assert identifier.provider_id == "openai"
    assert identifier.provider_model_id == "gpt-4o"
    assert identifier.to_wire_value() == "openai/gpt-4o"


def test_parse_model_identifier_normalizes_validation_error() -> None:
    """Invalid input becomes the shared application error contract."""
    with pytest.raises(AppException) as exc_info:
        parse_model_identifier("", field_name="model_id")

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc_info.value.context == {"field": "model_id"}
    assert exc_info.value.message == "Invalid model reference"
