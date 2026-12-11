"""Tests for authentication domain models."""

import uuid
from typing import Any

from filomesa.domain.auth.models import UserInfo
from filomesa.infrastructure.database.models import UserRole


class TestUserInfo:
    """Test cases for UserInfo."""

    def test_valid_user_info(self) -> None:
        """Test valid user info creation."""
        data: dict[str, Any] = {
            "id": uuid.UUID("00000000-0000-0000-0000-000000000001"),
            "username": "testuser",
            "email": "test@example.com",
            "role": UserRole.USER,
            "is_active": True,
        }
        schema = UserInfo(**data)

        assert schema.id == uuid.UUID("00000000-0000-0000-0000-000000000001")
        assert schema.username == "testuser"
        assert schema.email == "test@example.com"
        assert schema.role == UserRole.USER
        assert schema.is_active is True

    def test_user_info_without_email(self) -> None:
        """Test user info creation without email."""
        data: dict[str, Any] = {
            "id": uuid.UUID("00000000-0000-0000-0000-000000000001"),
            "username": "testuser",
            "email": None,
            "role": UserRole.ADMIN,
            "is_active": False,
        }
        schema = UserInfo(**data)

        assert schema.email is None
        assert schema.role == UserRole.ADMIN
        assert schema.is_active is False
