"""Tests for the dev-only fake startup guard."""

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.server.browser_check import validate_fake_startup


def test_fake_startup_requires_development_guard() -> None:
    with pytest.raises(AppException):
        validate_fake_startup(
            "http://127.0.0.1:49999/v1",
            "browser-check-provider",
            environ={"NODE_ENV": "production", "FILOMESA_BROWSER_CHECK_ALLOW": "1"},
        )


def test_fake_startup_accepts_loopback_v1_url() -> None:
    startup = validate_fake_startup(
        "http://127.0.0.1:49999/v1",
        "browser-check-provider",
        environ={"NODE_ENV": "development", "FILOMESA_BROWSER_CHECK_ALLOW": "1"},
    )

    assert startup.upstream_url == "http://127.0.0.1:49999/v1"


def test_fake_startup_rejects_reload() -> None:
    with pytest.raises(AppException) as exc_info:
        validate_fake_startup(
            "http://127.0.0.1:49999/v1",
            "browser-check-provider",
            reload_enabled=True,
            environ={"NODE_ENV": "development", "FILOMESA_BROWSER_CHECK_ALLOW": "1"},
        )

    assert exc_info.value.error_code is ServerErrorCode.CONFIGURATION_ERROR
    assert "--reload" in str(exc_info.value)


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://127.0.0.1:not-a-port/v1", "invalid port"),
        ("https://127.0.0.1:49999/v1", "HTTP loopback"),
        ("http://example.test:49999/v1", "HTTP loopback"),
        ("http://127.0.0.1:49999/v2", "end at /v1"),
        ("http://127.0.0.1:49999/v1?model=test", "end at /v1"),
    ],
)
def test_fake_startup_rejects_unsafe_upstream_urls(url: str, message: str) -> None:
    with pytest.raises(AppException, match=message):
        validate_fake_startup(
            url,
            "browser-check-provider",
            environ={"NODE_ENV": "development", "FILOMESA_BROWSER_CHECK_ALLOW": "1"},
        )
