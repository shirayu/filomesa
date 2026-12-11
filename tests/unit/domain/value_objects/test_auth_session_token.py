"""Tests for auth session token value objects."""

import pytest
from pydantic import TypeAdapter

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash, PlainAuthSessionToken


def test_plain_auth_session_token_accepts_minimum_length_string() -> None:
    token = PlainAuthSessionToken.validate("s" * 32)

    assert token == "s" * 32


def test_plain_auth_session_token_pydantic_schema_uses_validator() -> None:
    token = TypeAdapter(PlainAuthSessionToken).validate_python("s" * 32)

    assert token == "s" * 32
    assert isinstance(token, PlainAuthSessionToken)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (123, "Auth session token must be a string"),
        ("short", "Auth session token is too short"),
    ],
)
def test_plain_auth_session_token_rejects_invalid_values(value: object, message: str) -> None:
    with pytest.raises(AppException, match=message) as exc:
        PlainAuthSessionToken.validate(value)

    assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID


def test_auth_session_token_hash_accepts_sha256_hex_digest() -> None:
    token_hash = AuthSessionTokenHash.validate("a" * 64)

    assert token_hash == "a" * 64


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (123, "Auth session token hash must be a string"),
        ("a" * 63, "Auth session token hash must be a SHA-256 hex digest"),
        ("g" * 64, "Auth session token hash must be hexadecimal"),
    ],
)
def test_auth_session_token_hash_rejects_invalid_values(value: object, message: str) -> None:
    with pytest.raises(AppException, match=message) as exc:
        AuthSessionTokenHash.validate(value)

    assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
