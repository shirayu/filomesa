"""Tests for the application's calendar release version contract."""

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.app_release_version import AppReleaseVersion


@pytest.mark.parametrize(
    ("earlier", "later"),
    [
        ("2026.10.23.1", "2026.10.23.2"),
        ("2026.10.23.9", "2026.10.24.1"),
        ("2026.1.31.1", "2026.2.1.1"),
        ("2025.12.31.1", "2026.1.1.1"),
        ("2024.2.28.1", "2024.2.29.1"),
        ("2024.2.29.1", "2024.3.1.1"),
    ],
)
def test_calendar_release_versions_compare_in_release_order(earlier: str, later: str) -> None:
    assert AppReleaseVersion.parse(earlier) < AppReleaseVersion.parse(later)


@pytest.mark.parametrize(
    "value",
    [
        "1.2.3",
        "v2026.10.23.1",
        "2026.02.3.1",
        "2026.2.03.1",
        "2026.2.29.1",
        "2026.4.31.1",
        "2026.10.23.0",
        "2026.10.23.-1",
        f"{chr(0xFF12)}{chr(0xFF10)}{chr(0xFF12)}{chr(0xFF16)}.10.23.1",
    ],
)
def test_invalid_calendar_release_versions_are_rejected(value: str) -> None:
    with pytest.raises(AppException):
        AppReleaseVersion.parse(value)


def test_release_version_ordering_against_non_version_is_unsupported() -> None:
    version = AppReleaseVersion.parse("2026.10.23.1")

    with pytest.raises(TypeError):
        _ = version < "2026.10.23.2"  # pyright: ignore[reportOperatorIssue]  # intentionally compares against a non-version operand
    assert version.__lt__("2026.10.23.2") is NotImplemented
