"""Regression tests for server-side development diagnostics configuration."""

import pytest
from pydantic import ValidationError

from filomesa.infrastructure.config.environment_models import Environment
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings


def test_error_debug_details_default_is_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-pepper-00000000000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_STORAGE__BUCKET", "media")

    settings = EnvironmentSettings()  # pyright: ignore[reportCallIssue]  # Required values come from environment.

    assert settings.environment is Environment.PRODUCTION
    assert settings.error_debug_details_enabled is False


def test_unknown_environment_value_is_rejected_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-pepper-00000000000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_STORAGE__BUCKET", "media")
    monkeypatch.setenv("FILOMESA_ENVIRONMENT", "unknown")
    monkeypatch.setenv("FILOMESA_ERROR_DEBUG_DETAILS_ENABLED", "true")

    with pytest.raises(ValidationError, match="environment"):
        EnvironmentSettings()  # pyright: ignore[reportCallIssue]  # Required values come from environment.
