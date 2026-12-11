"""Tests for safe provider URL log representations."""

import pytest

from filomesa.infrastructure.providers.url_logging import safe_url_for_logging


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://[invalid", "<invalid-url>"),
        ("https:///provider/path", "<invalid-url>"),
    ],
)
def test_safe_url_for_logging_rejects_invalid_or_hostless_urls(url: str, expected: str) -> None:
    assert safe_url_for_logging(url) == expected
