"""Tests for authentication request schemas."""

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.presentation.schemas.requests.auth import LoginRequest


def test_login_request_normalizes_username() -> None:
    """Username should be trimmed and lowercased while password remains unchanged."""
    request = LoginRequest(username="  ADMIN ", password=SecretStr("Secret123"))

    assert request.username == "admin"
    assert request.password.get_secret_value() == "Secret123"


def test_login_request_trims_username_even_when_empty_after_trim() -> None:
    """Whitespace-only usernames should be normalized to empty string for consistent downstream handling."""
    request = LoginRequest(username="   ", password=SecretStr("x"))

    assert request.username == ""


def test_login_request_blocks_empty_password() -> None:
    """Password Field(min_length=1) should reject empty values without extra logic."""
    with pytest.raises(ValidationError) as exc:
        LoginRequest(username="user", password=SecretStr(""))

    assert "password" in str(exc.value)
