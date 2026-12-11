"""Regression tests for E2E browser context marker arguments."""

from __future__ import annotations

import pytest

from tests.e2e.conftest import _validate_browser_context_args


def test_validate_browser_context_args_preserves_string_keyed_options() -> None:
    options = {"locale": "en-US", "timezone_id": "UTC"}

    assert _validate_browser_context_args(options) is options


@pytest.mark.parametrize("value", ([], {1: "invalid"}, "invalid"))
def test_validate_browser_context_args_rejects_non_mapping_or_non_string_keys(value: object) -> None:
    with pytest.raises(TypeError):
        _validate_browser_context_args(value)
