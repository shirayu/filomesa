"""Tests for the auth session device label domain service."""

import pytest

from filomesa.domain.services.auth_session_device_info import AuthSessionDeviceInfoDomainService


@pytest.mark.parametrize(
    ("user_agent", "expected"),
    [
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Chrome on Windows",
        ),
        (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
            "Safari on macOS",
        ),
        (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Chrome on Linux",
        ),
        ("", None),
        (None, None),
        ("curl/8.4.0", "Unknown on Unknown"),
    ],
)
def test_derive_device_label(user_agent: str | None, expected: str | None) -> None:
    """Map the independently specified browser/OS examples to their labels."""
    assert AuthSessionDeviceInfoDomainService.derive_device_label(user_agent) == expected


def test_edge_takes_precedence_over_chrome_and_safari() -> None:
    """Chromium-based Edge User-Agents must be labeled as Edge."""
    user_agent = "Mozilla/5.0 Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0 Windows NT"

    assert AuthSessionDeviceInfoDomainService.derive_device_label(user_agent) == "Edge on Windows"
