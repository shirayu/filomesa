"""Tests for User domain entity."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.user_role import UserRole


class TestUser:
    """Test cases for User entity."""

    @pytest.fixture
    def valid_user_data(self) -> dict[str, Any]:
        """Valid user data for testing."""
        return {
            "id": uuid.uuid4(),
            "username": "testuser",
            "email": "test@example.com",
            "role": UserRole.USER,
            "is_active": True,
        }

    class TestUsernameValidation:
        """Test cases for username validation."""

        def test_create_user_with_valid_username(self, valid_user_data: dict[str, Any]) -> None:
            """Test creating user with valid username."""
            user = User(**valid_user_data)

            assert user.username == valid_user_data["username"]

        def test_username_validation_empty_string(self) -> None:
            """Test username validation with empty string."""
            with pytest.raises(ValueError, match="Username cannot be empty"):
                User(username="", email="test@example.com")

        def test_username_validation_whitespace_only(self) -> None:
            """Test username validation with whitespace only."""
            with pytest.raises(ValueError, match="Username cannot be empty"):
                User(username="   ", email="test@example.com")

        def test_username_validation_too_short(self) -> None:
            """Test username validation with too short username."""
            with pytest.raises(ValueError, match="Username must be at least 3 characters"):
                User(username="ab", email="test@example.com")

        def test_username_validation_too_long(self) -> None:
            """Test username validation with too long username."""
            long_username = "a" * 51  # Exceeds MAX_USERNAME_LENGTH (50)
            with pytest.raises(ValueError, match="Username must not exceed 50 characters"):
                User(username=long_username, email="test@example.com")

        def test_username_validation_strips_whitespace(self) -> None:
            """Test that username validation strips whitespace."""
            user = User(username="  testuser  ", email="test@example.com")

            assert user.username == "testuser"

        def test_username_validation_converts_to_lowercase(self) -> None:
            """Test that username is converted to lowercase."""
            user = User(username="TestUser", email="test@example.com")

            assert user.username == "testuser"

        def test_username_validation_valid_characters(self) -> None:
            """Test username with valid alphanumeric and allowed special characters."""
            valid_usernames = [
                "user123",
                "test_user",
                "test-user",
            ]

            for username in valid_usernames:
                user = User(username=username, email="test@example.com")
                assert user.username == username.lower()

        def test_username_validation_invalid_special_characters(self) -> None:
            """Test username with invalid special characters."""
            invalid_usernames = [
                "user@test",
                "user#test",
                "user$test",
                "user%test",
            ]

            for username in invalid_usernames:
                with pytest.raises(ValueError, match="Username must contain only alphanumeric characters"):
                    User(username=username, email="test@example.com")

        def test_username_validation_cannot_start_with_special_char(self) -> None:
            """Test username cannot start with forbidden special characters."""
            invalid_usernames = [
                "-username",
                "_username",
            ]

            for username in invalid_usernames:
                with pytest.raises(ValueError, match="Username cannot start or end with"):
                    User(username=username, email="test@example.com")

        def test_username_validation_cannot_end_with_special_char(self) -> None:
            """Test username cannot end with forbidden special characters."""
            invalid_usernames = [
                "username-",
                "username_",
            ]

            for username in invalid_usernames:
                with pytest.raises(ValueError, match="Username cannot start or end with"):
                    User(username=username, email="test@example.com")

    class TestRoleChecks:
        """Test cases for role checking methods."""

        def test_is_admin_true(self, valid_user_data: dict[str, Any]) -> None:
            """Test is_admin returns True for admin users."""
            user = User(**valid_user_data)
            user.role = UserRole.ADMIN

            assert user.is_admin() is True
            assert user.is_regular_user() is False

        def test_is_admin_false(self, valid_user_data: dict[str, Any]) -> None:
            """Test is_admin returns False for regular users."""
            user = User(**valid_user_data)
            user.role = UserRole.USER

            assert user.is_admin() is False
            assert user.is_regular_user() is True

        def test_is_regular_user_true(self, valid_user_data: dict[str, Any]) -> None:
            """Test is_regular_user returns True for regular users."""
            user = User(**valid_user_data)
            user.role = UserRole.USER

            assert user.is_regular_user() is True
            assert user.is_admin() is False

        def test_is_regular_user_false(self, valid_user_data: dict[str, Any]) -> None:
            """Test is_regular_user returns False for admin users."""
            user = User(**valid_user_data)
            user.role = UserRole.ADMIN

            assert user.is_regular_user() is False
            assert user.is_admin() is True

    class TestPermissionMethods:
        """Test cases for permission checking methods."""

        def test_can_manage_users_admin(self, valid_user_data: dict[str, Any]) -> None:
            """Test admin can manage users."""
            user = User(**valid_user_data)
            user.role = UserRole.ADMIN

            assert user.can_manage_users() is True

        def test_can_manage_users_regular_user(self, valid_user_data: dict[str, Any]) -> None:
            """Test regular user cannot manage users."""
            user = User(**valid_user_data)
            user.role = UserRole.USER

            assert user.can_manage_users() is False

        def test_can_create_api_keys_active(self, valid_user_data: dict[str, Any]) -> None:
            """Test active user can create API keys."""
            user = User(**valid_user_data)
            user.is_active = True

            assert user.can_create_api_keys() is True

        def test_can_create_api_keys_inactive(self, valid_user_data: dict[str, Any]) -> None:
            """Test inactive user cannot create API keys."""
            user = User(**valid_user_data)
            user.is_active = False

            assert user.can_create_api_keys() is False

    class TestActivationMethods:
        """Test cases for activate and deactivate methods."""

        def test_increment_token_version(self, valid_user_data: dict[str, Any]) -> None:
            """Test incrementing token version."""
            user = User(**valid_user_data)
            user.token_version = 2

            result = user.increment_token_version()

            assert result is user
            assert user.token_version == 3

        def test_activate(self, valid_user_data: dict[str, Any]) -> None:
            """Test activate method."""
            user = User(**valid_user_data)
            user.is_active = False

            result = user.activate()

            assert result is user  # Returns self
            assert user.is_active is True

        def test_deactivate(self, valid_user_data: dict[str, Any]) -> None:
            """Test deactivate method."""
            user = User(**valid_user_data)
            user.is_active = True

            result = user.deactivate()

            assert result is user  # Returns self
            assert user.is_active is False

        def test_activate_deactivate_chain(self, valid_user_data: dict[str, Any]) -> None:
            """Test chaining activate and deactivate methods."""
            user = User(**valid_user_data)

            result = user.activate().deactivate()

            assert result is user
            assert user.is_active is False

    class TestExpiration:
        """Test database-time user expiration semantics."""

        def test_unexpired_user_is_active(self, valid_user_data: dict[str, Any]) -> None:
            now = datetime(2026, 1, 1, tzinfo=UTC)
            user = User(**valid_user_data, expires_at=now + timedelta(seconds=1))

            assert user.is_active_at(now) is True

        @pytest.mark.parametrize("offset_seconds", [0, -1])
        def test_expired_at_boundary_or_before(self, valid_user_data: dict[str, Any], offset_seconds: int) -> None:
            now = datetime(2026, 1, 1, tzinfo=UTC)
            user = User(**valid_user_data, expires_at=now + timedelta(seconds=offset_seconds))

            assert user.is_active_at(now) is False

        def test_null_expiration_remains_active(self, valid_user_data: dict[str, Any]) -> None:
            now = datetime(2026, 1, 1, tzinfo=UTC)
            user = User(**valid_user_data, expires_at=None)

            assert user.is_active_at(now) is True

    class TestChangeRole:
        """Test cases for change_role method."""

        def test_change_role_user_to_admin(self, valid_user_data: dict[str, Any]) -> None:
            """Test changing user role from USER to ADMIN."""
            user = User(**valid_user_data)
            user.role = UserRole.USER

            result = user.change_role(UserRole.ADMIN)

            assert result is user  # Returns self
            assert user.role == UserRole.ADMIN
            assert user.is_admin() is True

        def test_change_role_admin_to_user(self, valid_user_data: dict[str, Any]) -> None:
            """Test changing user role from ADMIN to USER."""
            user = User(**valid_user_data)
            user.role = UserRole.ADMIN

            result = user.change_role(UserRole.USER)

            assert result is user
            assert user.role == UserRole.USER
            assert user.is_regular_user() is True

    class TestUpdateEmail:
        """Test cases for update_email method."""

        def test_update_email_valid(self, valid_user_data: dict[str, Any]) -> None:
            """Test updating email with valid address."""
            user = User(**valid_user_data)
            original_email = user.email

            new_email = "newemail@example.com"
            result = user.update_email(new_email)

            assert result is user  # Returns self
            assert user.email == new_email
            assert user.email != original_email

        def test_update_email_to_none(self, valid_user_data: dict[str, Any]) -> None:
            """Test updating email to None."""
            user = User(**valid_user_data)

            result = user.update_email(None)

            assert result is user
            assert user.email is None

        def test_update_email_from_none(self, valid_user_data: dict[str, Any]) -> None:
            """Test updating email from None to valid address."""
            user = User(**valid_user_data)
            user.email = None

            new_email = "email@example.com"
            result = user.update_email(new_email)

            assert result is user

    class TestValidateEmail:
        """Test cases for validate_email class method."""

        def test_validate_email_valid(self) -> None:
            """Test validate_email with valid email."""
            email = "valid@example.com"
            result = User.validate_email(email)

            assert result == email

        def test_validate_email_none(self) -> None:
            """Test validate_email with None."""
            result = User.validate_email(None)

            assert result is None

    class TestValidatePasswordStrength:
        """Test cases for validate_password_strength class method."""

        def test_validate_password_strength_valid(self) -> None:  # lint: allow-no-assert - valid input no-raise
            """Test password validation with valid password."""
            valid_password = "Test123!@#"

            # Should not raise exception
            User.validate_password_strength(valid_password)

        def test_validate_password_strength_too_short(self) -> None:
            """Test password validation with too short password."""
            with pytest.raises(ValueError, match="Password must be at least 8 characters"):
                User.validate_password_strength("Test1!")

        def test_validate_password_strength_too_long(self) -> None:
            """Test password validation with too long password."""
            long_password = "A" * 129 + "a1!"  # Exceeds MAX_PASSWORD_LENGTH (128)
            with pytest.raises(ValueError, match="Password must not exceed 128 characters"):
                User.validate_password_strength(long_password)

        def test_validate_password_strength_no_uppercase(self) -> None:
            """Test password validation without uppercase letter."""
            with pytest.raises(ValueError, match="uppercase letter"):
                User.validate_password_strength("test123!@#")

        def test_validate_password_strength_no_lowercase(self) -> None:
            """Test password validation without lowercase letter."""
            with pytest.raises(ValueError, match="lowercase letter"):
                User.validate_password_strength("TEST123!@#")

        def test_validate_password_strength_no_digit(self) -> None:
            """Test password validation without digit."""
            with pytest.raises(ValueError, match="digit"):
                User.validate_password_strength("TestTest!@#")

        def test_validate_password_strength_no_special_char(self) -> None:
            """Test password validation without special character."""
            with pytest.raises(ValueError, match="special character"):
                User.validate_password_strength("TestTest123")

        def test_validate_password_strength_multiple_errors(self) -> None:
            """Test password validation with multiple errors."""
            with pytest.raises(ValueError) as exc_info:
                User.validate_password_strength("test")

            error_message = str(exc_info.value)
            # Should contain multiple error messages
            assert "uppercase letter" in error_message
            assert "digit" in error_message
            assert "special character" in error_message

        def test_validate_password_strength_minimum_requirements(self) -> None:  # lint: allow-no-assert - no-raise
            """Test password with minimum requirements."""
            # Exactly 8 chars, 1 upper, 1 lower, 1 digit, 1 special
            User.validate_password_strength("Test123!")

        def test_validate_password_strength_various_special_chars(self) -> None:  # lint: allow-no-assert - accepted
            """Test password with various special characters."""
            special_chars = "!@#$%^&*"
            for char in special_chars:
                password = f"Test123{char}"
                # Should not raise exception
                User.validate_password_strength(password)

    class TestComplexScenarios:
        """Test cases for complex scenarios combining multiple features."""

        def test_user_lifecycle(self) -> None:
            """Test complete user lifecycle."""
            # Create user
            user = User(
                username="newuser",
                email="new@example.com",
                role=UserRole.USER,
            )

            # Verify initial state
            assert user.is_regular_user() is True
            assert user.is_active is True
            assert user.can_create_api_keys() is True

            # Promote to admin
            user.change_role(UserRole.ADMIN)
            assert user.is_admin() is True
            assert user.can_manage_users() is True

            # Deactivate
            user.deactivate()
            assert user.is_active is False
            assert user.can_create_api_keys() is False

            # Reactivate
            user.activate()
            assert user.is_active is True

        def test_user_with_optional_fields(self) -> None:
            """Test user with optional email field as None."""
            user = User(
                username="testuser",
                email=None,
                role=UserRole.USER,
            )

            assert user.email is None
            assert user.username == "testuser"

            # Update email later
            user.update_email("later@example.com")
            assert user.email == "later@example.com"

        def test_username_normalization(self) -> None:
            """Test username normalization in various scenarios."""
            # Mixed case with whitespace
            user = User(username="  TestUser123  ", email="test@example.com")
            assert user.username == "testuser123"

            # With allowed special characters
            user2 = User(username="Test_User-123", email="test2@example.com")
            assert user2.username == "test_user-123"
