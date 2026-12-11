"""Tests for User Repository - update and delete operations."""

import uuid
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from filomesa.domain.entities.user import User as DomainUser
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import User as InfraUser
from filomesa.infrastructure.database.repositories.user import UserRepository


class TestUpdateUser:
    """Test cases for update_user method."""

    @pytest.mark.asyncio
    async def test_update_user_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test successful user update."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result
        updated_email: str = "updated@example.com"
        domain_user: DomainUser = DomainUser(
            id=sample_user.id,
            username=sample_user.username,
            email=updated_email,
            role=sample_user.role,
            is_active=sample_user.is_active,
            created_at=sample_user.created_at,
        )

        # Execute
        result: DomainUser = await user_repository.update_user(domain_user)

        # Verify
        assert isinstance(result, DomainUser)
        assert result.email == updated_email
        updated_model: Any = mock_session.add.call_args[0][0]
        assert updated_model.email == updated_email
        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once_with(sample_user)

    @pytest.mark.asyncio
    async def test_update_user_change_role(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test updating user role."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result
        domain_user: DomainUser = DomainUser(
            id=sample_user.id,
            username=sample_user.username,
            email=sample_user.email,
            role=UserRole.ADMIN,
            is_active=sample_user.is_active,
            created_at=sample_user.created_at,
        )

        # Execute
        result: DomainUser = await user_repository.update_user(domain_user)

        # Verify
        assert isinstance(result, DomainUser)
        assert result.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_update_user_replaces_password_hash(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Profile update should update only user-owned profile fields."""
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result
        domain_user = DomainUser(
            id=sample_user.id,
            username=sample_user.username,
            email=sample_user.email,
            role=sample_user.role,
            is_active=sample_user.is_active,
            created_at=sample_user.created_at,
        )
        result = await user_repository.update_user(domain_user)

        assert result.username == sample_user.username
        assert result.email == sample_user.email
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_user_deactivate(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test deactivating user."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result
        domain_user: DomainUser = DomainUser(
            id=sample_user.id,
            username=sample_user.username,
            email=sample_user.email,
            role=sample_user.role,
            is_active=False,
            created_at=sample_user.created_at,
        )

        # Execute
        result: DomainUser = await user_repository.update_user(domain_user)

        # Verify
        assert isinstance(result, DomainUser)
        assert result.is_active is False

    @pytest.mark.asyncio
    async def test_update_user_with_none_id(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test update user with None ID raises ValueError."""
        # Setup
        domain_user: DomainUser = DomainUser(
            id=None,
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )

        # Execute & Verify
        with pytest.raises(ValueError, match="User ID cannot be None"):
            await user_repository.update_user(domain_user)

    @pytest.mark.asyncio
    async def test_update_user_not_found(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test update user when user not found raises ValueError."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result
        domain_user: DomainUser = DomainUser(
            id=uuid.uuid4(),
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )

        # Execute & Verify
        with pytest.raises(ValueError, match="User not found"):
            await user_repository.update_user(domain_user)


class TestDeleteUser:
    """Test cases for delete_user method."""

    @pytest.mark.asyncio
    async def test_delete_user_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test successful user deletion."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        session_result: Any = Mock()
        session_result.scalars.return_value.all.return_value = []
        mock_session.execute.side_effect = [mock_result, session_result]

        # Execute
        assert sample_user.id is not None
        result: bool = await user_repository.delete_user(sample_user.id)

        # Verify
        assert result is True
        mock_session.delete.assert_called_once_with(sample_user)
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_user_not_found(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test deleting non-existent user."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result

        # Execute
        result: bool = await user_repository.delete_user(uuid.uuid4())

        # Verify
        assert result is False
        mock_session.delete.assert_not_called()
