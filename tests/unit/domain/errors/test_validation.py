"""Tests for structured Pydantic validation error contexts."""

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from filomesa.domain.errors.validation import validation_error_context


class SampleModel(BaseModel):
    """Sample model with independently observable field errors."""

    name: str = Field(min_length=3)
    count: int = Field(gt=0)


class FrameworkValidationErrorSource:
    """Represent the shared error-details contract without depending on Pydantic."""

    def errors(self) -> Sequence[Mapping[str, Any]]:
        return [
            {
                "loc": ("body", "profile", "name"),
                "type": "string_too_short",
                "msg": "Name is too short",
            },
            {
                "loc": ("body", "profile", "name"),
                "type": "value_error",
                "msg": "Name is not accepted",
            },
            {"loc": ("query", "limit"), "type": "greater_than", "msg": "Limit must be positive"},
            {"loc": (), "type": "value_error", "msg": "Request is invalid"},
        ]


def test_validation_error_context_preserves_grouped_field_details() -> None:
    """Validation details should retain field paths, types, messages, and locations."""
    try:
        SampleModel(name="x", count=0)
    except ValidationError as exc:
        context = validation_error_context(exc)
    else:
        raise AssertionError("SampleModel should reject the invalid input")

    assert context == {
        "validation_errors": {
            "name": [
                {
                    "type": "string_too_short",
                    "message": "String should have at least 3 characters",
                    "location": ["name"],
                }
            ],
            "count": [
                {
                    "type": "greater_than",
                    "message": "Input should be greater than 0",
                    "location": ["count"],
                }
            ],
        }
    }


def test_validation_error_context_accepts_framework_compatible_error_source() -> None:
    """Validation details should support FastAPI-style locations and repeated fields."""
    assert validation_error_context(FrameworkValidationErrorSource()) == {
        "validation_errors": {
            "profile.name": [
                {
                    "type": "string_too_short",
                    "message": "Name is too short",
                    "location": ["body", "profile", "name"],
                },
                {
                    "type": "value_error",
                    "message": "Name is not accepted",
                    "location": ["body", "profile", "name"],
                },
            ],
            "limit": [
                {
                    "type": "greater_than",
                    "message": "Limit must be positive",
                    "location": ["query", "limit"],
                }
            ],
            "": [
                {
                    "type": "value_error",
                    "message": "Request is invalid",
                    "location": [],
                }
            ],
        }
    }
