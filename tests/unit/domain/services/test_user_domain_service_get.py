"""Tests for User Domain Service - get_user operations."""

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.services.user_domain_service import UserDomainService
from tests.unit.stubs.user_repositories import StubUserRepository


class TestUserDomainServiceGet:
    """Test cases for UserDomainService get_user operations."""

    @pytest.mark.asyncio
    async def test_get_user_by_id(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test getting user by ID."""
        assert sample_user.id is not None
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.get_user_by_id(sample_user.id)

        assert result == sample_user
        user_repository_stub.get_user_by_id_calls.assert_called_once_with(sample_user.id)

    @pytest.mark.asyncio
    async def test_get_user_by_username(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test getting user by username."""
        sample_user.username = "testuser"
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.get_user_by_username("testuser")

        assert result == sample_user
        user_repository_stub.get_user_by_username_calls.assert_called_once_with("testuser")

    @pytest.mark.asyncio
    async def test_get_user_by_username_empty(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
    ) -> None:
        """Test getting user by empty username."""
        result = await user_domain_service.get_user_by_username("")

        assert result is None
        user_repository_stub.get_user_by_username_calls.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_user_by_email(
        self,
        user_domain_service: UserDomainService,
        user_repository_stub: StubUserRepository,
        sample_user: User,
    ) -> None:
        """Test getting user by email."""
        email = "test@example.com"
        sample_user.email = email
        user_repository_stub.add_user(sample_user)

        result = await user_domain_service.get_user_by_email(email)

        assert result == sample_user
        user_repository_stub.get_user_by_email_calls.assert_called_once_with(email)
