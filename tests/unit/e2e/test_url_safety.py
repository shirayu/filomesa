"""Regression tests for E2E diagnostic URL handling."""

from tests.e2e.url_safety import safe_endpoint


def test_safe_endpoint_removes_userinfo_query_and_fragment() -> None:
    assert safe_endpoint("https://user:password@example.test/v1?token=synthetic#fragment") == "https://example.test/v1"
