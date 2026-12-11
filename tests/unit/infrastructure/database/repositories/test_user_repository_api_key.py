"""Tests for User Repository - API key operations."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import ApiKey as ApiKeyModel
from filomesa.infrastructure.database.models import User as InfraUser
from filomesa.infrastructure.database.repositories.user import UserRepository


class TestAddUserApiKey:
    """Test cases for add_user_api_key method."""

    @pytest.mark.asyncio
    async def test_add_user_api_key_success(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test successfully adding an API key to a user."""
        # Setup - mock user lookup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = sample_user

        # Mock refresh to set API key ID
        api_key_id = uuid.uuid4()

        async def mock_refresh(obj: Any) -> None:
            if isinstance(obj, ApiKeyModel):
                obj.id = api_key_id

        mock_session.execute.return_value = mock_user_result
        mock_session.refresh.side_effect = mock_refresh

        hashed_key = HashedApiKey.validate("$2b$12$test_hashed_api_key")
        expires_at = datetime.now(UTC) + timedelta(days=30)

        # Execute
        assert sample_user.id is not None
        result: DomainApiKey = await user_repository.add_user_api_key(
            user_id=sample_user.id,
            name="Test API Key",
            hashed_key=hashed_key,
            scope=UserRole.USER,
            expires_at=expires_at,
        )

        # Verify
        assert isinstance(result, DomainApiKey)
        assert result.id == api_key_id
        assert result.name == "Test API Key"
        assert result.scope == UserRole.USER
        assert result.created_by == sample_user.id
        assert result.expires_at == expires_at
        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_user_api_key_with_admin_scope(
        self, user_repository: UserRepository, mock_session: AsyncMock, admin_user: InfraUser
    ) -> None:
        """Test adding an admin-scoped API key."""
        # Setup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = admin_user

        async def mock_refresh(obj: Any) -> None:
            if isinstance(obj, ApiKeyModel):
                obj.id = uuid.uuid4()

        mock_session.execute.return_value = mock_user_result
        mock_session.refresh.side_effect = mock_refresh

        hashed_key = HashedApiKey.validate("$2b$12$admin_api_key_hash")

        # Execute
        assert admin_user.id is not None
        result: DomainApiKey = await user_repository.add_user_api_key(
            user_id=admin_user.id,
            name="Admin Key",
            hashed_key=hashed_key,
            scope=UserRole.ADMIN,
        )

        # Verify
        assert result.scope == UserRole.ADMIN
        assert result.created_by == admin_user.id

    @pytest.mark.asyncio
    async def test_add_user_api_key_without_expiration(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test adding an API key without expiration."""
        # Setup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = sample_user

        async def mock_refresh(obj: Any) -> None:
            if isinstance(obj, ApiKeyModel):
                obj.id = uuid.uuid4()

        mock_session.execute.return_value = mock_user_result
        mock_session.refresh.side_effect = mock_refresh

        hashed_key = HashedApiKey.validate("$2b$12$test_hashed_key")

        # Execute
        assert sample_user.id is not None
        result: DomainApiKey = await user_repository.add_user_api_key(
            user_id=sample_user.id,
            name="No Expiry Key",
            hashed_key=hashed_key,
            scope=UserRole.USER,
            expires_at=None,
        )

        # Verify
        assert result.expires_at is None

    @pytest.mark.asyncio
    async def test_add_user_api_key_user_not_found(
        self, user_repository: UserRepository, mock_session: AsyncMock
    ) -> None:
        """Test adding API key to non-existent user raises ValueError."""
        # Setup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_user_result

        hashed_key = HashedApiKey.validate("$2b$12$test_hash")
        user_id = uuid.uuid4()

        # Execute & Verify
        with pytest.raises(ValueError, match=f"User with ID {user_id} not found"):
            await user_repository.add_user_api_key(
                user_id=user_id,
                name="Test Key",
                hashed_key=hashed_key,
                scope=UserRole.USER,
            )

        # Session should not flush if user not found
        mock_session.flush.assert_not_called()


class TestRemoveUserApiKey:
    """Test cases for remove_user_api_key method."""

    @pytest.fixture
    def sample_api_key(self, sample_user: InfraUser) -> ApiKeyModel:
        """Sample API key for testing."""
        assert sample_user.id is not None
        return ApiKeyModel(
            id=uuid.UUID("00000000-0000-0000-0000-000000000100"),
            created_by=sample_user.id,
            name="Test Key",
            key_hash="$2b$12$test_hash",
            scope=UserRole.USER,
            is_active=True,
        )

    @pytest.mark.asyncio
    async def test_remove_user_api_key_success(
        self,
        user_repository: UserRepository,
        mock_session: AsyncMock,
        sample_user: InfraUser,
        sample_api_key: ApiKeyModel,
    ) -> None:
        """Test successfully removing an API key."""
        # Setup - mock user lookup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = sample_user

        # Mock API key lookup
        mock_api_key_result: Any = Mock()
        mock_api_key_result.scalar_one_or_none.return_value = sample_api_key

        mock_session.execute.side_effect = [mock_user_result, mock_api_key_result]

        # Execute
        assert sample_user.id is not None
        assert sample_api_key.id is not None
        result: bool = await user_repository.remove_user_api_key(user_id=sample_user.id, api_key_id=sample_api_key.id)

        # Verify
        assert result is True
        mock_session.delete.assert_called_once_with(sample_api_key)
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_remove_user_api_key_user_not_found(
        self, user_repository: UserRepository, mock_session: AsyncMock
    ) -> None:
        """Test removing API key when user not found returns False."""
        # Setup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = None
        mock_session.execute.return_value = mock_user_result

        # Execute
        result: bool = await user_repository.remove_user_api_key(user_id=uuid.uuid4(), api_key_id=uuid.uuid4())

        # Verify
        assert result is False
        mock_session.delete.assert_not_called()

    @pytest.mark.asyncio
    async def test_remove_user_api_key_not_found(
        self, user_repository: UserRepository, mock_session: AsyncMock, sample_user: InfraUser
    ) -> None:
        """Test removing non-existent API key returns False."""
        # Setup
        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = sample_user

        mock_api_key_result: Any = Mock()
        mock_api_key_result.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [mock_user_result, mock_api_key_result]

        # Execute
        assert sample_user.id is not None
        result: bool = await user_repository.remove_user_api_key(user_id=sample_user.id, api_key_id=uuid.uuid4())

        # Verify
        assert result is False
        mock_session.delete.assert_not_called()

    @pytest.mark.asyncio
    async def test_remove_user_api_key_wrong_owner(
        self,
        user_repository: UserRepository,
        mock_session: AsyncMock,
        sample_user: InfraUser,
        admin_user: InfraUser,
        sample_api_key: ApiKeyModel,
    ) -> None:
        """Test removing API key owned by different user returns False."""
        # Setup - API key belongs to admin_user, but sample_user tries to delete
        assert admin_user.id is not None
        sample_api_key.created_by = admin_user.id

        mock_user_result: Any = Mock()
        mock_user_result.scalars.return_value.first.return_value = sample_user

        mock_api_key_result: Any = Mock()
        mock_api_key_result.scalar_one_or_none.return_value = sample_api_key

        mock_session.execute.side_effect = [mock_user_result, mock_api_key_result]

        # Execute
        assert sample_user.id is not None
        assert sample_api_key.id is not None
        result: bool = await user_repository.remove_user_api_key(user_id=sample_user.id, api_key_id=sample_api_key.id)

        # Verify
        assert result is False
        mock_session.delete.assert_not_called()


class TestConvertToDomainApiKey:
    """Test cases for _convert_to_domain_api_key method."""

    @pytest.mark.asyncio
    async def test_convert_to_domain_api_key_full_data(
        self, user_repository: UserRepository, sample_user: InfraUser
    ) -> None:
        """Test converting API key model with all fields."""
        # Setup
        assert sample_user.id is not None
        api_key_model = ApiKeyModel(
            id=uuid.uuid4(),
            created_by=sample_user.id,
            name="Full Key",
            key_hash="$2b$12$test_hash",
            scope=UserRole.ADMIN,
            is_active=True,
            last_used_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=30),
            created_at=datetime.now(UTC),
        )

        # Execute
        result: DomainApiKey = user_repository._convert_to_domain_api_key(api_key_model)

        # Verify
        assert result.id == api_key_model.id
        assert result.name == "Full Key"
        assert result.scope == UserRole.ADMIN
        assert result.created_by == sample_user.id
        assert result.is_active is True
        assert result.last_used_at == api_key_model.last_used_at
        assert result.expires_at == api_key_model.expires_at
        assert result.created_at == api_key_model.created_at
        assert isinstance(result.hashed_key, HashedApiKey)

    @pytest.mark.asyncio
    async def test_convert_to_domain_api_key_minimal_data(
        self, user_repository: UserRepository, sample_user: InfraUser
    ) -> None:
        """Test converting API key model with minimal fields."""
        # Setup
        assert sample_user.id is not None
        api_key_model = ApiKeyModel(
            id=uuid.uuid4(),
            created_by=sample_user.id,
            name="Minimal Key",
            key_hash="$2b$12$minimal_hash",
            scope=UserRole.USER,
        )

        # Execute
        result: DomainApiKey = user_repository._convert_to_domain_api_key(api_key_model)

        # Verify
        assert result.name == "Minimal Key"
        assert result.scope == UserRole.USER
        assert result.last_used_at is None
        assert result.expires_at is None

    @pytest.mark.asyncio
    async def test_convert_to_domain_api_key_none_hash(
        self, user_repository: UserRepository, sample_user: InfraUser
    ) -> None:
        """Test converting API key model with None key_hash."""
        # Setup
        assert sample_user.id is not None
        api_key_model = ApiKeyModel(
            id=uuid.uuid4(),
            created_by=sample_user.id,
            name="No Hash Key",
            key_hash=None,  # pyright: ignore[reportArgumentType]  # Testing None hash edge case
            scope=UserRole.USER,
        )

        # Execute
        result: DomainApiKey = user_repository._convert_to_domain_api_key(api_key_model)

        # Verify
        assert result.hashed_key is None
