"""Tests for admin request schemas validation."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.infrastructure.database.models import UserRole
from filomesa.presentation.schemas.requests.admin import (
    AdminMediaAssetOperationRequest,
    CreateUserRequest,
    ResetUserPasswordRequest,
    UpdateUserRequest,
)


def test_admin_media_asset_operation_rejects_selection_over_batch_limit() -> None:
    with pytest.raises(ValidationError):
        AdminMediaAssetOperationRequest(
            batch_limit=1,
            media_asset_ids=(uuid.uuid4(), uuid.uuid4()),
        )


class TestCreateUserRequest:
    """Test cases for CreateUserRequest validation."""

    def test_valid_create_user_request(self) -> None:
        """Test valid user creation request."""
        request = CreateUserRequest(
            username="testuser",
            email="test@example.com",
            password=SecretStr("SecurePass123!"),
            role=UserRole.USER,
        )

        assert request.username == "testuser"
        assert request.email == "test@example.com"
        assert request.password is not None and request.password.get_secret_value() == "SecurePass123!"
        assert request.role == UserRole.USER

    def test_create_user_request_accepts_expiration(self) -> None:
        expires_at = datetime(2030, 1, 1, tzinfo=UTC)

        request = CreateUserRequest(
            username="testuser",
            password=SecretStr("SecurePass123!"),
            expires_at=expires_at,
        )

        assert request.expires_at == expires_at

    def test_valid_create_admin_request(self) -> None:
        """Test valid admin creation request."""
        request = CreateUserRequest(
            username="adminuser",
            email="admin@example.com",
            password=SecretStr("AdminPass456!"),
            role=UserRole.ADMIN,
        )

        assert request.username == "adminuser"
        assert request.role == UserRole.ADMIN

    def test_valid_request_without_email(self) -> None:
        """Test valid request without email."""
        request = CreateUserRequest(
            username="testuser",
            email=None,
            password=SecretStr("SecurePass123!"),
            role=UserRole.USER,
        )

        assert request.username == "testuser"
        assert request.email is None

    def test_username_too_short(self) -> None:
        """Test that username shorter than minimum length is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="ab",
                email="test@example.com",
                password=SecretStr("SecurePass123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("username",) for error in errors)

    def test_username_invalid_characters(self) -> None:
        """Test that username with invalid characters is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="test@user",
                email="test@example.com",
                password=SecretStr("SecurePass123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("username",) for error in errors)

    def test_username_starts_with_hyphen(self) -> None:
        """Test that username starting with hyphen is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="-testuser",
                email="test@example.com",
                password=SecretStr("SecurePass123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("username",) for error in errors)

    def test_username_ends_with_underscore(self) -> None:
        """Test that username ending with underscore is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser_",
                email="test@example.com",
                password=SecretStr("SecurePass123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("username",) for error in errors)

    def test_username_normalized_to_lowercase(self) -> None:
        """Test that username is normalized to lowercase."""
        request = CreateUserRequest(
            username="TestUser",
            email="test@example.com",
            password=SecretStr("SecurePass123!"),
            role=UserRole.USER,
        )

        assert request.username == "testuser"

    def test_password_too_short(self) -> None:
        """Test that password shorter than minimum length is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser",
                email="test@example.com",
                password=SecretStr("Short1!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("password",) for error in errors)

    def test_password_missing_uppercase(self) -> None:
        """Test that password without uppercase letter is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser",
                email="test@example.com",
                password=SecretStr("securepass123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("password",) for error in errors)
        assert any("uppercase" in str(error["msg"]).lower() for error in errors)

    def test_password_missing_lowercase(self) -> None:
        """Test that password without lowercase letter is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser",
                email="test@example.com",
                password=SecretStr("SECUREPASS123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("password",) for error in errors)
        assert any("lowercase" in str(error["msg"]).lower() for error in errors)

    def test_password_missing_digit(self) -> None:
        """Test that password without digit is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser",
                email="test@example.com",
                password=SecretStr("SecurePass!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("password",) for error in errors)
        assert any("digit" in str(error["msg"]).lower() for error in errors)

    def test_password_missing_special_character(self) -> None:
        """Test that password without special character is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser",
                email="test@example.com",
                password=SecretStr("SecurePass123"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("password",) for error in errors)
        assert any("special" in str(error["msg"]).lower() for error in errors)

    def test_invalid_email_format(self) -> None:
        """Test that invalid email format is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            CreateUserRequest(
                username="testuser",
                email="invalid-email",
                password=SecretStr("SecurePass123!"),
                role=UserRole.USER,
            )

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("email",) for error in errors)

    def test_email_validation_calls_domain_entity(self) -> None:
        """Test that email validation uses domain entity validation."""
        from unittest.mock import patch

        with patch("filomesa.domain.entities.user.User.validate_email") as mock_validate:
            mock_validate.return_value = "test@example.com"

            request = CreateUserRequest(
                username="testuser",
                email="test@example.com",
                password=SecretStr("SecurePass123!"),
                role=UserRole.USER,
            )

            # Verify domain validation was called
            mock_validate.assert_called_once()
            assert request.email == "test@example.com"

    def test_email_validation_error_handling(self) -> None:
        """Test that email validation errors are properly re-raised."""
        from unittest.mock import patch

        with patch("filomesa.domain.entities.user.User.validate_email") as mock_validate:
            mock_validate.side_effect = ValueError("Invalid email domain")

            with pytest.raises(ValidationError) as exc_info:
                CreateUserRequest(
                    username="testuser",
                    email="test@example.com",
                    password=SecretStr("SecurePass123!"),
                    role=UserRole.USER,
                )

            mock_validate.assert_called_once()
            errors = exc_info.value.errors()
            assert any(error["loc"] == ("email",) for error in errors)
            assert any("Invalid email domain" in str(error["msg"]) for error in errors)


class TestUpdateUserRequest:
    """Test cases for UpdateUserRequest validation."""

    def test_valid_update_username_only(self) -> None:
        """Test valid update with username only."""
        request = UpdateUserRequest(username="newusername")

        assert request.username == "newusername"
        assert request.email is None
        assert request.role is None

    def test_valid_update_all_fields(self) -> None:
        """Test valid update with all fields."""
        request = UpdateUserRequest(
            username="newusername",
            email="newemail@example.com",
            role=UserRole.ADMIN,
            is_active=False,
        )

        assert request.username == "newusername"
        assert request.email == "newemail@example.com"
        assert request.role == UserRole.ADMIN
        assert request.is_active is False

    def test_none_values_accepted(self) -> None:
        """Test that None values are accepted for optional fields."""
        request = UpdateUserRequest(
            username=None,
            email=None,
            role=None,
            is_active=None,
        )

        assert request.username is None
        assert request.email is None
        assert request.role is None
        assert request.is_active is None

    @pytest.mark.parametrize("payload", [{}, {"expires_at": None}])
    def test_update_request_tracks_expiration_field_presence(self, payload: dict[str, object]) -> None:
        request = UpdateUserRequest.model_validate(payload)

        assert request.expires_at is None
        assert ("expires_at" in request.model_fields_set) is ("expires_at" in payload)

    def test_rejects_password_as_an_unknown_field(self) -> None:
        """Password reset must use the dedicated request contract."""
        with pytest.raises(ValidationError) as exc_info:
            UpdateUserRequest.model_validate({"password": "NewSecurePass123!"})

        assert any(error["type"] == "extra_forbidden" for error in exc_info.value.errors())

    def test_update_username_too_short(self) -> None:
        """Test that username shorter than minimum length is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            UpdateUserRequest(username="ab")

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("username",) for error in errors)

    def test_update_username_invalid_characters(self) -> None:
        """Test that username with invalid characters is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            UpdateUserRequest(username="test@user")

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("username",) for error in errors)

    def test_update_username_normalized_to_lowercase(self) -> None:
        """Test that username is normalized to lowercase."""
        request = UpdateUserRequest(username="NewUsername")

        assert request.username == "newusername"

    def test_update_invalid_email_format(self) -> None:
        """Test that invalid email format is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            UpdateUserRequest(email="invalid-email")

        errors = exc_info.value.errors()
        assert any(error["loc"] == ("email",) for error in errors)

    def test_update_email_validation_calls_domain_entity(self) -> None:
        """Test that email validation uses domain entity validation."""
        from unittest.mock import patch

        with patch("filomesa.domain.entities.user.User.validate_email") as mock_validate:
            mock_validate.return_value = "newemail@example.com"

            request = UpdateUserRequest(email="newemail@example.com")

            # Verify domain validation was called
            mock_validate.assert_called_once()
            assert request.email == "newemail@example.com"

    def test_update_email_validation_error_handling(self) -> None:
        """Test that email validation errors are properly re-raised."""
        from unittest.mock import patch

        with patch("filomesa.domain.entities.user.User.validate_email") as mock_validate:
            mock_validate.side_effect = ValueError("Invalid email domain")

            with pytest.raises(ValidationError) as exc_info:
                UpdateUserRequest(email="test@example.com")

            mock_validate.assert_called_once()
            errors = exc_info.value.errors()
            assert any(error["loc"] == ("email",) for error in errors)
            assert any("Invalid email domain" in str(error["msg"]) for error in errors)


class TestResetUserPasswordRequest:
    """Test cases for the closed admin password reset request contract."""

    def test_valid_reset_password_request(self) -> None:
        request = ResetUserPasswordRequest(password=SecretStr("NewSecurePass123!"))

        assert request.password.get_secret_value() == "NewSecurePass123!"

    @pytest.mark.parametrize(
        "password",
        [
            "Short1!",
            "securepass123!",
            "SECUREPASS123!",
            "SecurePass!",
            "SecurePass123",
        ],
    )
    def test_rejects_passwords_missing_a_complexity_requirement(self, password: str) -> None:
        with pytest.raises(ValidationError) as exc_info:
            ResetUserPasswordRequest(password=SecretStr(password))

        assert any(error["loc"] == ("password",) for error in exc_info.value.errors())

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            ResetUserPasswordRequest.model_validate({"password": "NewSecurePass123!", "role": "user"})

        assert any(error["type"] == "extra_forbidden" for error in exc_info.value.errors())
