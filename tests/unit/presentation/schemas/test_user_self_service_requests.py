"""Tests for authenticated-user request contracts."""

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.domain.constants import PasswordValidationSettings
from filomesa.presentation.schemas.requests.user_self_service import ChangePasswordRequest, UpdateMeRequest


@pytest.mark.parametrize(
    "password",
    ["SecurePass123!", "Abcdefgh1@", "A1bcdefgh<"],
)
def test_change_password_accepts_passwords_matching_complexity_contract(password: str) -> None:
    request = ChangePasswordRequest(current_password=SecretStr("old"), new_password=SecretStr(password))

    assert request.new_password.get_secret_value() == password


@pytest.mark.parametrize(
    "password",
    ["securepass123!", "SECUREPASS123!", "SecurePassword!", "SecurePassword123", "short1!"],
)
def test_change_password_rejects_passwords_missing_a_complexity_requirement(password: str) -> None:
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password=SecretStr("old"), new_password=SecretStr(password))


def test_change_password_exposes_pattern_only_for_new_password() -> None:
    schema = ChangePasswordRequest.model_json_schema()["properties"]

    assert schema["new_password"]["pattern"] == PasswordValidationSettings.COMPLEXITY_PATTERN
    assert "pattern" not in schema["current_password"]
    assert schema["current_password"]["maxLength"] == 128


def test_change_password_rejects_current_password_over_contract_limit() -> None:
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password=SecretStr("x" * 129), new_password=SecretStr("NewPassword456!"))


@pytest.mark.parametrize(
    ("password", "valid"),
    [
        ("Aa1!aaaa", True),
        ("Abcdef1!x", True),
        (" Aa1!aaa", True),
        ("\u00c4bcdef1!", False),
        ("Abcdef\u0661!", False),
        ("Abcdef1\uff01", False),
        ("Abc\ndef1!", False),
    ],
)
def test_change_password_uses_printable_ascii_contract(password: str, valid: bool) -> None:
    """Password acceptance follows the independently fixed ASCII contract."""
    if valid:
        request = ChangePasswordRequest(current_password=SecretStr("old"), new_password=SecretStr(password))
        assert request.new_password.get_secret_value() == password
    else:
        with pytest.raises(ValidationError):
            ChangePasswordRequest(current_password=SecretStr("old"), new_password=SecretStr(password))


def test_update_me_accepts_empty_body_and_forbids_unknown_fields() -> None:
    assert UpdateMeRequest().model_dump() == {"username": None, "email": None}

    with pytest.raises(ValidationError):
        UpdateMeRequest.model_validate({"id": "client-supplied-id"})
