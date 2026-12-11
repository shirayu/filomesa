"""Tests for CreateApiKeyUseCase."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.api_key.create import (
    CreateApiKeyUseCase,
    CreateApiKeyUseCaseRequest,
    CreateApiKeyUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_encryption_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestCreateApiKeyUseCase:
    """Test cases for CreateApiKeyUseCase."""

    @pytest.fixture
    def stub_uow(self) -> StubUnitOfWork:
        """Stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def encryption_domain_service(self) -> EncryptionDomainService:
        """Stub encryption domain service."""
        return create_stub_encryption_domain_service()

    @pytest.fixture
    def use_case(
        self,
        stub_uow: StubUnitOfWork,
        encryption_domain_service: EncryptionDomainService,
    ) -> CreateApiKeyUseCase:
        """Create CreateApiKeyUseCase instance."""
        return CreateApiKeyUseCase(unit_of_work=stub_uow, encryption_service=encryption_domain_service)

    @pytest.fixture
    def sample_user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_user(
        self,
        sample_user_id: uuid.UUID,
        stub_uow: StubUnitOfWork,
        sample_user_factory: Callable[..., User],
    ) -> User:
        """Sample user in repository."""
        stub_user_repository = stub_uow.user
        user = sample_user_factory(user_id=sample_user_id)
        stub_user_repository._users[sample_user_id] = user
        return user

    @pytest.mark.asyncio
    async def test_create_api_key_success_regular_user(
        self,
        use_case: CreateApiKeyUseCase,
        stub_uow: StubUnitOfWork,
        sample_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful API key creation for regular user."""
        # Setup
        request = CreateApiKeyUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.USER,
            name="Test API Key",
            scope=UserRole.USER,
            expires_at=None,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, CreateApiKeyUseCaseResponse)
        assert len(result.api_key) > 0  # Key was generated
        assert result.api_key_entity.name == "Test API Key"
        assert result.api_key_entity.scope == UserRole.USER
        assert result.api_key_entity.created_by == sample_user_id
        stub_uow.assert_committed()

    @pytest.mark.asyncio
    async def test_create_api_key_success_admin_user(
        self,
        use_case: CreateApiKeyUseCase,
        sample_user_id: uuid.UUID,
        stub_uow: StubUnitOfWork,
    ) -> None:
        """Test successful API key creation for admin user with admin scope."""
        # Setup - create admin user
        admin_user = User(
            id=sample_user_id,
            username="adminuser",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        stub_uow.user._users[sample_user_id] = admin_user

        request = CreateApiKeyUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.ADMIN,
            name="Admin API Key",
            scope=UserRole.ADMIN,
            expires_at=None,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.api_key) > 0  # Key was generated
        assert result.api_key_entity.scope == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_create_api_key_with_expiration(
        self,
        use_case: CreateApiKeyUseCase,
        stub_uow: StubUnitOfWork,
        sample_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test API key creation with expiration date."""
        # Setup
        expires_at = datetime.now(UTC).replace(microsecond=0)
        request = CreateApiKeyUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.USER,
            name="Expiring API Key",
            scope=UserRole.USER,
            expires_at=expires_at,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert len(result.api_key) > 0  # Key was generated
        assert result.api_key_entity.expires_at == expires_at
        stub_uow.assert_committed()

    @pytest.mark.asyncio
    async def test_create_api_key_user_id_missing(self, use_case: CreateApiKeyUseCase) -> None:
        """Test API key creation with missing user ID."""
        # Setup
        request = CreateApiKeyUseCaseRequest(
            user_id=None,
            user_role=UserRole.USER,
            name="Test API Key",
            scope=UserRole.USER,
            expires_at=None,
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        assert "User ID is required" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_create_api_key_insufficient_privileges_for_admin_scope(self, use_case: CreateApiKeyUseCase) -> None:
        """Test API key creation when regular user tries to create admin scope."""
        # Setup
        request = CreateApiKeyUseCaseRequest(
            user_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            user_role=UserRole.USER,  # Regular user
            name="Admin API Key",
            scope=UserRole.ADMIN,  # Trying to create admin scope
            expires_at=None,
        )

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == AuthErrorCode.API_KEY_SCOPE_INVALID
        assert "Insufficient privileges to create admin-scoped API key" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_create_api_key_admin_can_create_user_scope(
        self,
        use_case: CreateApiKeyUseCase,
        sample_user_id: uuid.UUID,
        stub_uow: StubUnitOfWork,
    ) -> None:
        """Test that admin user can create user-scoped API key (downgrade permission)."""
        # Setup - create admin user
        admin_user = User(
            id=sample_user_id,
            username="adminuser",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        stub_uow.user._users[sample_user_id] = admin_user

        request = CreateApiKeyUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.ADMIN,  # Admin user
            name="User Scope API Key",
            scope=UserRole.USER,  # Creating user scope (downgrade)
            expires_at=None,
        )

        # Execute
        result = await use_case.execute(request)

        # Verify - should succeed
        assert len(result.api_key) > 0  # Key was generated
        assert result.api_key_entity.scope == UserRole.USER

        # Execute
        result = await use_case.execute(request)

        # Verify types
        assert isinstance(result, CreateApiKeyUseCaseResponse)
        assert isinstance(result.api_key, str)
        assert isinstance(result.api_key_entity, ApiKey)
        assert isinstance(result.api_key_entity.id, uuid.UUID)
        assert isinstance(result.api_key_entity.scope, UserRole)

    @pytest.mark.asyncio
    async def test_create_api_key_value_error_translated_to_app_exception(
        self,
        stub_uow: StubUnitOfWork,
        encryption_domain_service: EncryptionDomainService,
        sample_user_id: uuid.UUID,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Domain ValueError should be converted into AppException."""

        use_case = CreateApiKeyUseCase(unit_of_work=stub_uow, encryption_service=encryption_domain_service)
        stub_uow.user._users[sample_user_id] = User(
            id=sample_user_id,
            username="adminuser",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        create_api_key = AsyncMock(
            spec=ApiKeyDomainService.create_api_key,
            side_effect=ValueError("API key name cannot be empty"),
        )
        monkeypatch.setattr("filomesa.usecase.api_key.create.ApiKeyDomainService.create_api_key", create_api_key)

        request = CreateApiKeyUseCaseRequest(
            user_id=sample_user_id,
            user_role=UserRole.ADMIN,
            name="",
            scope=UserRole.ADMIN,
            expires_at=None,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == AuthErrorCode.API_KEY_NAME_REQUIRED
        assert "API key name cannot be empty" in str(exc_info.value)
        create_api_key.assert_awaited_once()
        stub_uow.assert_not_committed()
        stub_uow.assert_rolled_back()
