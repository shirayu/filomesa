"""Tests for ApiKey domain entity."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.user_role import UserRole


class TestApiKey:
    """Test cases for ApiKey entity."""

    @pytest.fixture
    def sample_user_id(self) -> uuid.UUID:
        """Sample user ID for testing."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def valid_api_key_data(self, sample_user_id: uuid.UUID) -> dict[str, Any]:
        """Valid API key data for testing."""
        return {
            "id": uuid.uuid4(),
            "name": "Test API Key",
            "scope": UserRole.USER,
            "hashed_key": HashedApiKey.validate("hashed_key_value"),
            "is_active": True,
            "created_by": sample_user_id,
        }

    class TestValidation:
        """Test cases for field validation."""

        def test_create_api_key_with_valid_data(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test creating API key with valid data."""
            api_key = ApiKey(**valid_api_key_data)

            assert api_key.name == valid_api_key_data["name"]
            assert api_key.scope == valid_api_key_data["scope"]
            assert api_key.is_active is True

        def test_name_validation_empty_string(self, sample_user_id: uuid.UUID) -> None:
            """Test name validation with empty string."""
            with pytest.raises(ValueError, match="API key name is required and cannot be empty"):
                ApiKey(
                    name="",
                    scope=UserRole.USER,
                    created_by=sample_user_id,
                )

        def test_name_validation_whitespace_only(self, sample_user_id: uuid.UUID) -> None:
            """Test name validation with whitespace only."""
            with pytest.raises(ValueError, match="API key name is required and cannot be empty"):
                ApiKey(
                    name="   ",
                    scope=UserRole.USER,
                    created_by=sample_user_id,
                )

        def test_name_validation_too_long(self, sample_user_id: uuid.UUID) -> None:
            """Test name validation with name too long."""
            long_name = "a" * 101  # Exceeds MAX_NAME_LENGTH (100)
            with pytest.raises(ValueError, match="API key name must not exceed 100 characters"):
                ApiKey(
                    name=long_name,
                    scope=UserRole.USER,
                    created_by=sample_user_id,
                )

        def test_name_validation_strips_whitespace(self, sample_user_id: uuid.UUID) -> None:
            """Test that name validation strips leading/trailing whitespace."""
            api_key = ApiKey(
                name="  Test Key  ",
                scope=UserRole.USER,
                created_by=sample_user_id,
            )

            assert api_key.name == "Test Key"

    class TestIsExpired:
        """Test cases for is_expired method."""

        def test_is_expired_with_no_expiration(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_expired when expires_at is None."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.expires_at = None

            assert api_key.is_expired() is False

        def test_is_expired_with_future_expiration(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_expired with future expiration date."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.expires_at = datetime.now(UTC) + timedelta(days=30)

            assert api_key.is_expired() is False

        def test_is_expired_with_past_expiration(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_expired with past expiration date."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.expires_at = datetime.now(UTC) - timedelta(days=1)

            assert api_key.is_expired() is True

        def test_is_expired_with_current_time(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_expired with expiration at current time."""
            api_key = ApiKey(**valid_api_key_data)
            # Set to very recent past (milliseconds ago) to ensure it's expired
            api_key.expires_at = datetime.now(UTC) - timedelta(milliseconds=1)

            assert api_key.is_expired() is True

    class TestIsValid:
        """Test cases for is_valid method."""

        def test_is_valid_active_and_not_expired(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_valid when active and not expired."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = True
            api_key.expires_at = datetime.now(UTC) + timedelta(days=30)

            assert api_key.is_valid() is True

        def test_is_valid_inactive(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_valid when inactive."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = False
            api_key.expires_at = datetime.now(UTC) + timedelta(days=30)

            assert api_key.is_valid() is False

        def test_is_valid_expired(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_valid when expired."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = True
            api_key.expires_at = datetime.now(UTC) - timedelta(days=1)

            assert api_key.is_valid() is False

        def test_is_valid_inactive_and_expired(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_valid when both inactive and expired."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = False
            api_key.expires_at = datetime.now(UTC) - timedelta(days=1)

            assert api_key.is_valid() is False

        def test_is_valid_no_expiration(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test is_valid with no expiration date."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = True
            api_key.expires_at = None

            assert api_key.is_valid() is True

    class TestActivationMethods:
        """Test cases for activate and deactivate methods."""

        def test_deactivate(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test deactivate method."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = True

            result = api_key.deactivate()

            assert result is api_key  # Returns self
            assert api_key.is_active is False

        def test_activate(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test activate method."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.is_active = False

            result = api_key.activate()

            assert result is api_key  # Returns self
            assert api_key.is_active is True

    class TestUpdateLastUsed:
        """Test cases for update_last_used method."""

        def test_update_last_used(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test update_last_used method."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.last_used_at = None

            before = datetime.now(UTC)
            result = api_key.update_last_used()
            after = datetime.now(UTC)

            assert result is api_key  # Returns self
            assert api_key.last_used_at is not None
            assert before <= api_key.last_used_at <= after

        def test_update_last_used_overwrites_existing(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test that update_last_used overwrites existing timestamp."""
            api_key = ApiKey(**valid_api_key_data)
            old_timestamp = datetime.now(UTC) - timedelta(hours=1)
            api_key.last_used_at = old_timestamp

            result = api_key.update_last_used()

            assert result is api_key
            assert api_key.last_used_at is not None
            assert api_key.last_used_at > old_timestamp

    class TestScopeMethods:
        """Test cases for scope checking methods."""

        def test_has_admin_scope_true(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test has_admin_scope returns True for admin scope."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN

            assert api_key.has_admin_scope() is True

        def test_has_admin_scope_false(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test has_admin_scope returns False for user scope."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.USER

            assert api_key.has_admin_scope() is False

        def test_has_user_scope_true(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test has_user_scope returns True for user scope."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.USER

            assert api_key.has_user_scope() is True

        def test_has_user_scope_false(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test has_user_scope returns False for admin scope."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN

            assert api_key.has_user_scope() is False

    class TestAccessPermissionMethods:
        """Test cases for can_access_* methods."""

        def test_can_access_admin_endpoints_valid_admin(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test admin endpoint access with valid admin key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN
            api_key.is_active = True
            api_key.expires_at = datetime.now(UTC) + timedelta(days=30)

            assert api_key.can_access_admin_endpoints() is True

        def test_can_access_admin_endpoints_valid_user(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test admin endpoint access with valid user key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.USER
            api_key.is_active = True
            api_key.expires_at = datetime.now(UTC) + timedelta(days=30)

            assert api_key.can_access_admin_endpoints() is False

        def test_can_access_admin_endpoints_inactive_admin(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test admin endpoint access with inactive admin key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN
            api_key.is_active = False

            assert api_key.can_access_admin_endpoints() is False

        def test_can_access_admin_endpoints_expired_admin(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test admin endpoint access with expired admin key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN
            api_key.is_active = True
            api_key.expires_at = datetime.now(UTC) - timedelta(days=1)

            assert api_key.can_access_admin_endpoints() is False

        def test_can_access_user_endpoints_valid_admin(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test user endpoint access with valid admin key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN
            api_key.is_active = True
            api_key.expires_at = datetime.now(UTC) + timedelta(days=30)

            assert api_key.can_access_user_endpoints() is True

    class TestRename:
        """Test cases for rename method."""

        def test_rename_valid_name(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test rename with valid name."""
            api_key = ApiKey(**valid_api_key_data)
            original_name = api_key.name

            result = api_key.rename("New API Key Name")

            assert result is api_key  # Returns self
            assert api_key.name == "New API Key Name"
            assert api_key.name != original_name

        def test_rename_strips_whitespace(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test rename strips whitespace."""
            api_key = ApiKey(**valid_api_key_data)

            result = api_key.rename("  New Name  ")

            assert result is api_key
            assert api_key.name == "New Name"

        def test_rename_with_empty_string_raises_error(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test rename with empty string raises error."""
            api_key = ApiKey(**valid_api_key_data)

            with pytest.raises(ValueError, match="API key name is required and cannot be empty"):
                api_key.rename("")

        def test_rename_with_too_long_name_raises_error(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test rename with too long name raises error."""
            api_key = ApiKey(**valid_api_key_data)
            long_name = "a" * 101  # Exceeds MAX_NAME_LENGTH (100)

            with pytest.raises(ValueError, match="API key name must not exceed 100 characters"):
                api_key.rename(long_name)

    class TestCanBeCreatedByUser:
        """Test cases for can_be_created_by_user method."""

        def test_user_can_create_user_key(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test user can create user-scoped API key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.USER

            assert api_key.can_be_created_by_user(UserRole.USER) is True

        def test_user_cannot_create_admin_key(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test user cannot create admin-scoped API key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN

            assert api_key.can_be_created_by_user(UserRole.USER) is False

        def test_admin_can_create_user_key(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test admin can create user-scoped API key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.USER

            assert api_key.can_be_created_by_user(UserRole.ADMIN) is True

        def test_admin_can_create_admin_key(self, valid_api_key_data: dict[str, Any]) -> None:
            """Test admin can create admin-scoped API key."""
            api_key = ApiKey(**valid_api_key_data)
            api_key.scope = UserRole.ADMIN

            assert api_key.can_be_created_by_user(UserRole.ADMIN) is True

    class TestValidateUserKeyLimit:
        """Test cases for validate_user_key_limit method."""

        def test_validate_user_key_limit_within_limit(self) -> None:  # lint: allow-no-assert - within-limit no-raise
            """Test validation passes when within limit."""
            # Should not raise exception
            ApiKey.validate_user_key_limit(current_count=5, max_keys=10)

        def test_validate_user_key_limit_at_limit(self) -> None:
            """Test validation fails when at limit."""
            with pytest.raises(ValueError, match="Maximum of 10 API keys per user exceeded"):
                ApiKey.validate_user_key_limit(current_count=10, max_keys=10)

        def test_validate_user_key_limit_exceeds_limit(self) -> None:
            """Test validation fails when exceeding limit."""
            with pytest.raises(ValueError, match="Maximum of 10 API keys per user exceeded"):
                ApiKey.validate_user_key_limit(current_count=11, max_keys=10)

        def test_validate_user_key_limit_uses_default(self) -> None:
            """Test validation uses default limit when not specified."""
            # Default limit is 10
            with pytest.raises(ValueError, match="Maximum of 10 API keys per user exceeded"):
                ApiKey.validate_user_key_limit(current_count=10)

        def test_validate_user_key_limit_zero_count(self) -> None:  # lint: allow-no-assert - zero-count no-raise
            """Test validation passes with zero count."""
            # Should not raise exception
            ApiKey.validate_user_key_limit(current_count=0, max_keys=10)
