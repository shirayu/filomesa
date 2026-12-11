"""Tests for User Repository - create_user operations."""

import uuid
from typing import Any
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User as DomainUser
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.repositories.user import UserRepository


class TestCreateUser:
    """Test cases for create_user method."""

    @pytest.mark.asyncio
    async def test_create_user_success(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test successful user creation."""

        # Setup
        # Mock refresh to set the ID
        async def mock_refresh(user: Any) -> None:
            user.id = uuid.uuid4()

        mock_session.refresh.side_effect = mock_refresh

        # Execute
        result: DomainUser = await user_repository.create_user(
            username="newuser",
            email="new@example.com",
        )

        # Verify
        assert isinstance(result, DomainUser)
        assert result.username == "newuser"
        assert result.email == "new@example.com"
        assert result.role == UserRole.USER
        assert result.is_active is True
        added_user: Any = mock_session.add.call_args[0][0]
        assert not hasattr(added_user, "hashed_password")

        # Verify session operations
        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_user_with_admin_role(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test creating user with admin role."""

        async def mock_refresh(user: Any) -> None:
            user.id = uuid.uuid4()

        mock_session.refresh.side_effect = mock_refresh

        # Execute
        result: DomainUser = await user_repository.create_user(
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
        )

        # Verify
        assert isinstance(result, DomainUser)
        assert result.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_create_user_without_email(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test creating user without email."""

        async def mock_refresh(user: Any) -> None:
            user.id = uuid.uuid4()

        mock_session.refresh.side_effect = mock_refresh

        # Execute
        result: DomainUser = await user_repository.create_user(
            username="nomail",
            email=None,
        )

        # Verify
        assert isinstance(result, DomainUser)
        assert result.username == "nomail"
        assert result.email is None
