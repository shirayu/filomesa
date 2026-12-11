"""Common fixtures for domain service tests."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.user_role import UserRole
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.user_repositories import StubLocalCredentialRepository, StubUserRepository


@pytest.fixture
def user_repository_stub() -> StubUserRepository:
    """Provide stub user repository."""
    return StubUserRepository()


@pytest.fixture
def password_domain_service_stub() -> PasswordDomainService:
    """Provide stub password domain service."""
    return create_stub_password_domain_service()


@pytest.fixture
def user_domain_service(
    user_repository_stub: StubUserRepository,
    password_domain_service_stub: PasswordDomainService,
) -> UserDomainService:
    """UserDomainService instance with stubbed dependencies."""
    return UserDomainService(
        user_repository_stub,
        password_domain_service_stub,
        StubLocalCredentialRepository(user_repository_stub),
    )


@pytest.fixture
def sample_user() -> User:
    """Sample user entity for testing."""
    return User(
        id=uuid4(),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
    )


@pytest.fixture
def sample_admin() -> User:
    """Sample admin user for testing."""
    return User(
        id=uuid4(),
        username="adminuser",
        email="admin@example.com",
        role=UserRole.ADMIN,
        is_active=True,
    )


@pytest.fixture
def sample_domain_api_key() -> DomainApiKey:
    """Provide the standard domain API key used by API-key service tests."""
    return DomainApiKey(
        id=uuid4(),
        created_by=UUID("00000000-0000-0000-0000-000000000001"),
        name="Test API Key",
        hashed_key=HashedApiKey.validate("hashed_key_value"),
        scope=UserRole.USER,
        is_active=True,
        last_used_at=None,
        expires_at=datetime.now(UTC) + timedelta(days=30),
        created_at=datetime.now(UTC),
    )
