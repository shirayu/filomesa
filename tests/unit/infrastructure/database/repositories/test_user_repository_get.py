"""Tests for User Repository - get_user operations."""

import uuid
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from filomesa.domain.entities.user import User as DomainUser
from filomesa.infrastructure.database.models import User as InfraUser
from filomesa.infrastructure.database.repositories.user import UserRepository


class TestGetUserById:
    """Test cases for get_user_by_id method."""

    @pytest.mark.asyncio
    async def test_get_user_by_id_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test successful user retrieval by ID."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result

        # Execute
        assert sample_user.id is not None
        result: DomainUser | None = await user_repository.get_user_by_id(sample_user.id)

        # Verify
        assert isinstance(result, DomainUser)
        assert result.id == sample_user.id
        assert result.username == sample_user.username
        assert result.email == sample_user.email
        assert result.role == sample_user.role
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_by_id_not_found(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test user retrieval when user not found."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result

        # Execute
        result: DomainUser | None = await user_repository.get_user_by_id(uuid.uuid4())

        # Verify
        assert result is None

    @pytest.mark.asyncio
    async def test_get_user_by_id_for_update_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test locked user retrieval by ID."""
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result

        assert sample_user.id is not None
        result: DomainUser | None = await user_repository.get_user_by_id_for_update(sample_user.id)

        assert isinstance(result, DomainUser)
        assert result.id == sample_user.id
        executed_stmt = mock_session.execute.call_args.args[0]
        assert executed_stmt._for_update_arg is not None

    @pytest.mark.asyncio
    async def test_get_user_by_id_for_update_not_found(
        self, user_repository: UserRepository, mock_session: AsyncMock
    ) -> None:
        """Test locked user retrieval when user is missing."""
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result

        result: DomainUser | None = await user_repository.get_user_by_id_for_update(uuid.uuid4())

        assert result is None
        executed_stmt = mock_session.execute.call_args.args[0]
        assert executed_stmt._for_update_arg is not None


class TestGetUserByUsername:
    """Test cases for get_user_by_username method."""

    @pytest.mark.asyncio
    async def test_get_user_by_username_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test successful user retrieval by username."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result

        # Execute
        result: DomainUser | None = await user_repository.get_user_by_username("testuser")

        # Verify
        assert isinstance(result, DomainUser)
        assert result.id == sample_user.id
        assert result.username == sample_user.username
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_by_username_not_found(
        self, user_repository: UserRepository, mock_session: AsyncMock
    ) -> None:
        """Test user retrieval when username not found."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result

        # Execute
        result: DomainUser | None = await user_repository.get_user_by_username("nonexistent")

        # Verify
        assert result is None


class TestGetUserByEmail:
    """Test cases for get_user_by_email method."""

    @pytest.mark.asyncio
    async def test_get_user_by_email_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test successful user retrieval by email."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = sample_user
        mock_session.execute.return_value = mock_result

        # Execute
        result: DomainUser | None = await user_repository.get_user_by_email("test@example.com")

        # Verify
        assert isinstance(result, DomainUser)
        assert result.id == sample_user.id
        assert result.email == sample_user.email

    @pytest.mark.asyncio
    async def test_get_user_by_email_not_found(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test user retrieval when email not found."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_result

        # Execute
        result: DomainUser | None = await user_repository.get_user_by_email("nonexistent@example.com")

        # Verify
        assert result is None
