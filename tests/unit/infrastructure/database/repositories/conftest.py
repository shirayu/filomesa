"""Common fixtures for User Repository tests."""

import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import User as InfraUser
from filomesa.infrastructure.database.repositories.user import UserRepository


@pytest.fixture
def mock_session() -> AsyncMock:
    """Mock database session."""
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def user_repository(mock_session: AsyncMock) -> UserRepository:
    """UserRepository instance with mocked session."""
    return UserRepository(mock_session)


@pytest.fixture
def sample_user() -> InfraUser:
    """Sample user for testing."""
    return InfraUser(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
    )


@pytest.fixture
def admin_user() -> InfraUser:
    """Sample admin user for testing."""
    return InfraUser(
        id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
        username="admin",
        email="admin@example.com",
        role=UserRole.ADMIN,
        is_active=True,
    )
