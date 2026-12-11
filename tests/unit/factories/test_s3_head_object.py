"""Regression tests for the S3 head-object boundary contract."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tests.factories import validate_s3_head_object


def test_validate_s3_head_object_exposes_required_metadata() -> None:
    result = validate_s3_head_object({"ContentType": "image/jpeg", "ContentLength": 12})

    assert result.content_type == "image/jpeg"


@pytest.mark.parametrize(
    "value",
    (
        [],
        {"ContentType": 123},
        {"ContentLength": 12},
    ),
)
def test_validate_s3_head_object_rejects_wrong_result_shape(value: object) -> None:
    with pytest.raises(ValidationError):
        validate_s3_head_object(value)
