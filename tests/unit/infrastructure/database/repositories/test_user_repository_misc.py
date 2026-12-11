"""Tests for User Repository - list, count, and miscellaneous operations."""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from filomesa.domain.entities.user import User as DomainUser
from filomesa.infrastructure.database.models import User as InfraUser
from filomesa.infrastructure.database.repositories.user import UserRepository


class TestListUsers:
    """Test cases for list_users method."""

    @pytest.mark.asyncio
    async def test_list_users_default_pagination(
        self,
        user_repository: UserRepository,
        mock_session: AsyncMock,
        sample_user: InfraUser,
        admin_user: InfraUser,
    ) -> None:
        """Test listing users with default pagination."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.all.return_value = [sample_user, admin_user]
        mock_session.execute.return_value = mock_result

        # Execute
        result: list[DomainUser] = await user_repository.list_users(offset=0, limit=100)

        # Verify
        assert len(result) == 2
        assert all(isinstance(user, DomainUser) for user in result)
        ids: set[uuid.UUID] = {u.id for u in result if u.id is not None}
        assert ids == {sample_user.id, admin_user.id}

    @pytest.mark.asyncio
    async def test_list_users_custom_pagination(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test listing users with custom pagination."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.all.return_value = [sample_user]
        mock_session.execute.return_value = mock_result

        # Execute
        result: list[DomainUser] = await user_repository.list_users(offset=10, limit=5)

        # Verify
        assert len(result) == 1
        assert isinstance(result[0], DomainUser)

    @pytest.mark.asyncio
    async def test_list_users_empty_result(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test listing users when no users exist."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        # Execute
        result: list[DomainUser] = await user_repository.list_users(offset=0, limit=100)

        # Verify
        assert len(result) == 0
        assert result == []


class TestCountUsers:
    """Test cases for count_users method."""

    @pytest.mark.asyncio
    async def test_count_users_with_results(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test counting users when users exist."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalar.return_value = 5
        mock_session.execute.return_value = mock_result

        # Execute
        result: int = await user_repository.count_users()

        # Verify
        assert result == 5

    @pytest.mark.asyncio
    async def test_count_users_empty_database(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test counting users when no users exist."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalar.return_value = 0
        mock_session.execute.return_value = mock_result

        # Execute
        result: int = await user_repository.count_users()

        # Verify
        assert result == 0

    @pytest.mark.asyncio
    async def test_count_users_none_result(self, user_repository: UserRepository, mock_session: AsyncMock) -> None:
        """Test counting users when query returns None."""
        # Setup
        mock_result: Any = Mock()
        mock_result.scalar.return_value = None
        mock_session.execute.return_value = mock_result

        # Execute
        result: int = await user_repository.count_users()

        # Verify
        assert result == 0


class TestLocalCredentialRepository:
    @pytest.mark.asyncio
    async def test_authentication_query_returns_user_with_local_hash(
        self, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository

        mock_result: Any = Mock()
        mock_result.first.return_value = (sample_user, "stored-hash")
        mock_session.execute.return_value = mock_result

        result = await LocalCredentialRepository(mock_session).get_user_with_password_hash("testuser")

        assert result is not None
        domain_user, password_hash = result
        assert isinstance(domain_user, DomainUser)
        assert domain_user.username == sample_user.username
        assert password_hash == "stored-hash"
        executed_stmt = mock_session.execute.call_args.args[0]
        assert "local_credentials" in str(executed_stmt)

    @pytest.mark.asyncio
    async def test_authentication_query_returns_none_without_credential(self, mock_session: AsyncMock) -> None:
        from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository

        mock_result: Any = Mock()
        mock_result.first.return_value = None
        mock_session.execute.return_value = mock_result

        assert await LocalCredentialRepository(mock_session).get_user_with_password_hash("missing") is None

    @pytest.mark.asyncio
    async def test_locked_credential_hash_lookup(self, mock_session: AsyncMock) -> None:
        from types import SimpleNamespace

        from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository

        mock_result: Any = Mock()
        mock_result.scalar_one_or_none.return_value = SimpleNamespace(password_hash="stored-hash")
        mock_session.execute.return_value = mock_result

        password_hash = await LocalCredentialRepository(mock_session).get_password_hash_for_update(uuid.uuid4())

        assert password_hash == "stored-hash"
        executed_stmt = mock_session.execute.call_args.args[0]
        assert executed_stmt._for_update_arg is not None

    @pytest.mark.asyncio
    async def test_password_replacement_rejects_missing_credential(self, mock_session: AsyncMock) -> None:
        from filomesa.domain.errors.codes import AuthErrorCode
        from filomesa.domain.errors.exceptions import AppException
        from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository

        mock_result: Any = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        with pytest.raises(AppException) as exc_info:
            await LocalCredentialRepository(mock_session).replace_password(
                uuid.uuid4(), "new-password-hash", datetime.now(UTC)
            )

        assert exc_info.value.error_code == AuthErrorCode.USER_NOT_FOUND
        mock_session.flush.assert_not_awaited()
