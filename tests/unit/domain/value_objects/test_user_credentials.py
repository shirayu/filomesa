"""Tests for UserCredentials value object."""

from typing import Any

import pytest
from pydantic import ValidationError
from pytest import MonkeyPatch

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_credentials import (
    UserCredentials,
    ensure_password_strength,
    normalize_username,
)


class TestUserCredentials:
    """Test cases for UserCredentials value object."""

    def test_valid_credentials_with_email(self) -> None:
        """Test creating valid credentials with email."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
            email="test@example.com",
        )

        assert credentials.username == "testuser"
        assert credentials.password == "SecurePass123!"
        assert credentials.email == "test@example.com"
        assert credentials.is_valid()
        assert credentials.has_email()

    def test_valid_credentials_without_email(self) -> None:
        """Test creating valid credentials without email."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
        )

        assert credentials.username == "testuser"
        assert credentials.password == "SecurePass123!"
        assert credentials.email is None
        assert credentials.is_valid()
        assert not credentials.has_email()

    def test_username_normalization(self) -> None:
        """Test that username is normalized to lowercase."""
        credentials = UserCredentials(
            username="TestUser",
            password="SecurePass123!",
        )

        assert credentials.username == "testuser"

    def test_username_too_short(self) -> None:
        """Test username that is too short."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="ab",  # Only 2 characters
                password="SecurePass123!",
            )
        assert "at least 3 characters" in str(exc_info.value)

    def test_username_too_long(self) -> None:
        """Test username that is too long."""
        long_username = "a" * 51  # 51 characters
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username=long_username,
                password="SecurePass123!",
            )
        assert "at most 50 characters" in str(exc_info.value)

    def test_username_empty(self) -> None:
        """Test empty username."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="",
                password="SecurePass123!",
            )
        # Pydantic's min_length constraint catches this first
        assert "at least 3 characters" in str(exc_info.value)

    def test_username_whitespace_only(self) -> None:
        """Test username with only whitespace."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="   ",
                password="SecurePass123!",
            )
        assert "Username cannot be empty" in str(exc_info.value)

    def test_username_with_invalid_characters(self) -> None:
        """Test username with invalid special characters."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="test@user",
                password="SecurePass123!",
            )
        assert "must contain only alphanumeric characters" in str(exc_info.value)

    def test_username_starts_with_forbidden_char(self) -> None:
        """Test username starting with forbidden character."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="_testuser",
                password="SecurePass123!",
            )
        assert "cannot start or end with" in str(exc_info.value)

    def test_username_ends_with_forbidden_char(self) -> None:
        """Test username ending with forbidden character."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser_",
                password="SecurePass123!",
            )
        assert "cannot start or end with" in str(exc_info.value)

    def test_username_with_allowed_special_chars(self) -> None:
        """Test username with allowed special characters in middle."""
        credentials = UserCredentials(
            username="test_user",
            password="SecurePass123!",
        )
        assert credentials.username == "test_user"

    def test_password_too_short(self) -> None:
        """Test password that is too short."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser",
                password="Short1!",  # Only 7 characters
            )
        assert "at least 8 characters" in str(exc_info.value)

    def test_password_too_long(self) -> None:
        """Test password that is too long."""
        long_password = "A1!" + "a" * 126  # 129 characters
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser",
                password=long_password,
            )
        assert "at most 128 characters" in str(exc_info.value)

    def test_password_missing_uppercase(self) -> None:
        """Test password without uppercase letter."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser",
                password="password123!",
            )
        assert "uppercase letter" in str(exc_info.value)

    def test_password_missing_lowercase(self) -> None:
        """Test password without lowercase letter."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser",
                password="PASSWORD123!",
            )
        assert "lowercase letter" in str(exc_info.value)

    def test_password_missing_digit(self) -> None:
        """Test password without digit."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser",
                password="Password!",
            )
        assert "digit" in str(exc_info.value)

    def test_password_missing_special_char(self) -> None:
        """Test password without special character."""
        with pytest.raises(ValidationError) as exc_info:
            UserCredentials(
                username="testuser",
                password="Password123",
            )
        assert "special character" in str(exc_info.value)

    def test_password_with_various_special_chars(self) -> None:
        """Test password with different valid special characters."""
        special_chars = ["!", "@", "#", "$", "%", "^", "&", "*"]
        for char in special_chars:
            credentials = UserCredentials(
                username="testuser",
                password=f"Password123{char}",
            )
            assert credentials.password == f"Password123{char}"

    def test_immutability(self) -> None:
        """Test that credentials object is immutable."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
        )

        with pytest.raises(ValidationError):
            credentials.username = "newuser"

    def test_is_valid_method(self) -> None:
        """Test is_valid method returns True for valid credentials."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
        )
        assert credentials.is_valid() is True

    def test_has_email_with_email(self) -> None:
        """Test has_email returns True when email is provided."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
            email="test@example.com",
        )
        assert credentials.has_email() is True

    def test_has_email_without_email(self) -> None:
        """Test has_email returns False when email is not provided."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
        )
        assert credentials.has_email() is False

    def test_credentials_equality(self) -> None:
        """Test that credentials with same values are equal."""
        creds1 = UserCredentials(
            username="testuser",
            password="SecurePass123!",
            email="test@example.com",
        )
        creds2 = UserCredentials(
            username="testuser",
            password="SecurePass123!",
            email="test@example.com",
        )
        assert creds1 == creds2

    def test_username_with_numbers(self) -> None:
        """Test username with numbers is valid."""
        credentials = UserCredentials(
            username="testuser123",
            password="SecurePass123!",
        )
        assert credentials.username == "testuser123"

    def test_username_with_underscore_in_middle(self) -> None:
        """Test username with underscore in middle is valid."""
        credentials = UserCredentials(
            username="test_user_123",
            password="SecurePass123!",
        )
        assert credentials.username == "test_user_123"

    def test_password_minimum_requirements(self) -> None:
        """Test password with exactly minimum requirements."""
        credentials = UserCredentials(
            username="testuser",
            password="Aa1!aaaa",  # Minimum 8 chars with all requirements
        )
        assert credentials.password == "Aa1!aaaa"

    @pytest.mark.parametrize(
        "password",
        ["\u00c4bcdef1!", "Abcdef\u0661!", "Abcdef1\uff01", "Abc\ndef1!", "\x7fAbcdef1!"],
    )
    def test_password_rejects_non_printable_ascii(self, password: str) -> None:
        """Password validation accepts only printable ASCII characters."""
        with pytest.raises(ValidationError):
            UserCredentials(username="testuser", password=password)

    def test_normalize_username_helper(self) -> None:
        """normalize_username trims and lowercases values."""
        assert normalize_username("  Test_User  ") == "test_user"

    def test_normalize_username_invalid(self) -> None:
        """normalize_username raises AppException for invalid input."""
        with pytest.raises(AppException) as exc_info:
            normalize_username("")

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED

    def test_ensure_password_strength_multiple_failures(self) -> None:
        """ensure_password_strength reports weak passwords."""
        with pytest.raises(AppException) as exc_info:
            ensure_password_strength("weak")

        assert exc_info.value.error_code == ValidationErrorCode.PASSWORD_WEAK
        assert "uppercase letter" in (exc_info.value.message or "")

    def test_is_valid_raises_app_exception_on_validation_error(self, monkeypatch: MonkeyPatch) -> None:
        """is_valid converts ValidationError into AppException."""
        credentials = UserCredentials(
            username="testuser",
            password="SecurePass123!",
        )

        def fake_model_dump(self: UserCredentials, *args: Any, **kwargs: Any) -> dict[str, str]:
            return {"username": "ab", "password": "short", "email": "not-an-email"}

        monkeypatch.setattr(UserCredentials, "model_dump", fake_model_dump)

        with pytest.raises(AppException) as exc_info:
            credentials.is_valid()

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
