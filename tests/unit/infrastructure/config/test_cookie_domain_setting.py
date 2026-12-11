"""Tests for the optional cookie_domain environment setting."""

import pytest
from pydantic import ValidationError

from filomesa.infrastructure.config.environment_settings import EnvironmentSettings

_REQUIRED_ENVIRONMENT = {
    "FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER": "test-pepper-00000000000000000000",
    "FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER": "test-session-pepper-000000000000",
    "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN": "test-runtime-write-token-000000000000000000000",
    "FILOMESA_STORAGE__BUCKET": "media",
}


def _load_environment_settings(
    monkeypatch: pytest.MonkeyPatch, cookie_domain: str | None = None
) -> EnvironmentSettings:
    for name, value in _REQUIRED_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    if cookie_domain is not None:
        monkeypatch.setenv("FILOMESA_AUTH__COOKIE_DOMAIN", cookie_domain)
    return EnvironmentSettings()  # pyright: ignore[reportCallIssue]


def test_cookie_domain_defaults_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset cookie_domain preserves host-only cookie behavior."""
    assert _load_environment_settings(monkeypatch).auth.cookie_domain is None


def test_accepts_valid_cookie_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _load_environment_settings(monkeypatch, cookie_domain=".filomesa.example")

    assert settings.auth.cookie_domain == ".filomesa.example"


@pytest.mark.parametrize("cookie_domain", ["", ".com", "example", "localhost"])
def test_rejects_too_narrow_or_empty_cookie_domain(cookie_domain: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Values that are not at least two labels cannot be a valid Domain attribute."""
    with pytest.raises(ValidationError, match="cookie_domain"):
        _load_environment_settings(monkeypatch, cookie_domain=cookie_domain)
