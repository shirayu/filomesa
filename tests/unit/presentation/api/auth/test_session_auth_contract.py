"""Contract tests for the DB-backed browser session auth shape."""

from datetime import UTC, datetime

import pytest

from filomesa.presentation.constants import AuthCookieName, auth_cookie_name
from filomesa.presentation.schemas.responses.auth import LoginResponse, RefreshTokenResponse, UserResponse


def test_auth_cookie_contract_uses_session_cookie_name() -> None:
    assert getattr(AuthCookieName, "SESSION", None) == "filomesa_session"
    assert not hasattr(AuthCookieName, "ACCESS_TOKEN")


@pytest.mark.parametrize(
    ("name", "secure", "expected"),
    [
        (AuthCookieName.SESSION, True, "__Secure-filomesa_session"),
        (AuthCookieName.REFRESH_TOKEN, True, "__Secure-filomesa_refresh_token"),
        (AuthCookieName.CSRF_TOKEN, True, "__Secure-filomesa_csrf_token"),
        (AuthCookieName.SESSION, False, "filomesa_session"),
        (AuthCookieName.REFRESH_TOKEN, False, "filomesa_refresh_token"),
        (AuthCookieName.CSRF_TOKEN, False, "filomesa_csrf_token"),
    ],
)
def test_secure_cookies_use_the_secure_prefix_and_others_keep_the_base_name(
    name: AuthCookieName, secure: bool, expected: str
) -> None:
    assert auth_cookie_name(name, secure=secure) == expected


def test_login_response_contract_uses_session_expiry() -> None:
    assert set(LoginResponse.model_fields) == {"user", "session_expires_at"}
    assert LoginResponse.model_fields["session_expires_at"].annotation == datetime
    assert "token_type" not in LoginResponse.model_fields
    assert "expires_in" not in LoginResponse.model_fields


def test_refresh_response_contract_uses_session_expiry_only() -> None:
    assert set(RefreshTokenResponse.model_fields) == {"session_expires_at"}
    assert RefreshTokenResponse.model_fields["session_expires_at"].annotation == datetime
    assert "token_type" not in RefreshTokenResponse.model_fields
    assert "expires_in" not in RefreshTokenResponse.model_fields


def test_me_response_contract_uses_session_expiry() -> None:
    assert "session_expires_at" in UserResponse.model_fields
    assert UserResponse.model_fields["session_expires_at"].annotation == datetime | None
    assert "access_expires_at" not in UserResponse.model_fields


def test_response_session_expiry_is_serialized_as_datetime() -> None:
    session_expires_at = datetime(2026, 1, 1, tzinfo=UTC)

    response = UserResponse.model_validate(
        {
            "id": "00000000-0000-0000-0000-000000000010",
            "username": "testuser",
            "email": "test@example.com",
            "role": "user",
            "is_active": True,
            "session_expires_at": session_expires_at,
        }
    )

    assert response.session_expires_at == session_expires_at
