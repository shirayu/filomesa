"""Tests for provider-neutral chat parameter parsing."""

from __future__ import annotations

from typing import Any

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.usecase.chat.parameter_parsing import parse_stop_param


@pytest.mark.parametrize(
    "invalid_stop",
    [("done", 1), {"done", 1}],
    ids=["tuple", "set"],
)
def test_parse_stop_param_rejects_non_string_sequence_member(
    invalid_stop: tuple[object, ...] | set[object],
) -> None:
    raw_params: dict[str, Any] = {"stop": invalid_stop, "temperature": 0.5}

    with pytest.raises(AppException) as exc_info:
        parse_stop_param(raw_params)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc_info.value.context["validation_errors"]
    assert raw_params == {"temperature": 0.5}


def test_parse_stop_param_rejects_non_string_list_member() -> None:
    raw_params: dict[str, Any] = {"stop": ["done", 1], "temperature": 0.5}

    with pytest.raises(AppException) as exc_info:
        parse_stop_param(raw_params)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc_info.value.context["validation_errors"]
    assert raw_params == {"temperature": 0.5}
