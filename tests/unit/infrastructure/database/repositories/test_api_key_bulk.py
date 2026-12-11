"""Tests for API Key Repository bulk operations and edge cases."""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import ApiKey as InfraApiKey
from filomesa.infrastructure.database.models import User as InfraUser
from filomesa.infrastructure.database.repositories.api_key import ApiKeyRepository


class TestApiKeyRepository:
    """Test cases for ApiKeyRepository."""

    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        """Mock database session."""
        session: AsyncMock = AsyncMock(spec=AsyncSession)
        # Mock the result.scalar_one_or_none() chain
        mock_result: Any = Mock()
        mock_result.scalar_one_or_none = Mock()
        mock_result.all = Mock(return_value=[])
        mock_result.scalars = Mock()
        mock_result.scalars.return_value.all = Mock(return_value=[])
        session.execute.return_value = mock_result
        return session

    @pytest.fixture
    def api_key_repository(self, mock_session: AsyncMock) -> ApiKeyRepository:
        """ApiKeyRepository instance with mocked session."""
        return ApiKeyRepository(mock_session)

    @pytest.fixture
    def sample_api_key(self) -> InfraApiKey:
        """Sample API key for testing."""
        return InfraApiKey(
            id=uuid.uuid4(),
            created_by=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            name="Test API Key",
            key_hash="hashed_key_value",
            scope=UserRole.USER,
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=datetime.now(UTC),
        )

    @pytest.fixture
    def sample_user(self) -> InfraUser:
        """Sample user for testing."""
        return InfraUser(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
        )

    @pytest.fixture
    def admin_user(self) -> InfraUser:
        """Sample admin user for testing."""
        return InfraUser(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )

    class TestListApiKeysByUser:
        """Test cases for list_api_keys_by_user method."""

        @pytest.mark.asyncio
        async def test_list_api_keys_by_user_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
            sample_user: InfraUser,
        ) -> None:
            """Test listing API keys for a specific user."""
            mock_result: Any = Mock()
            mock_result.all.return_value = [(sample_api_key, sample_user)]
            mock_session.execute.return_value = mock_result

            result: list[DomainApiKey] = await api_key_repository.list_api_keys_by_user(
                sample_api_key.created_by, 0, 10
            )

            assert len(result) == 1
            assert isinstance(result[0], DomainApiKey)
            assert result[0].id == sample_api_key.id

        @pytest.mark.asyncio
        async def test_list_api_keys_by_user_empty(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test listing API keys when user has no keys."""
            mock_result: Any = Mock()
            mock_result.all.return_value = []
            mock_session.execute.return_value = mock_result

            result: list[DomainApiKey] = await api_key_repository.list_api_keys_by_user(uuid.uuid4(), 0, 10)

            assert result == []

    class TestListAllApiKeys:
        """Test cases for list_all_api_keys method."""

        @pytest.mark.asyncio
        async def test_list_all_api_keys_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
            sample_user: InfraUser,
        ) -> None:
            """Test listing all API keys."""
            mock_result: Any = Mock()
            mock_result.all.return_value = [(sample_api_key, sample_user)]
            mock_session.execute.return_value = mock_result

            result: list[DomainApiKey] = await api_key_repository.list_all_api_keys(0, 10)

            assert len(result) == 1
            assert isinstance(result[0], DomainApiKey)
            assert result[0].id == sample_api_key.id

        @pytest.mark.asyncio
        async def test_list_all_api_keys_empty(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test listing all API keys when none exist."""
            mock_result: Any = Mock()
            mock_result.all.return_value = []
            mock_session.execute.return_value = mock_result

            result: list[DomainApiKey] = await api_key_repository.list_all_api_keys(0, 10)

            assert result == []

    class TestUpdateApiKey:
        """Test cases for update_api_key method."""

        @pytest.mark.asyncio
        async def test_update_api_key_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test successful API key update."""
            # Setup
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            domain_api_key: DomainApiKey = DomainApiKey(
                id=sample_api_key.id,
                name="Updated Name",
                scope=UserRole.ADMIN,
                hashed_key=HashedApiKey.validate("updated_hash"),
                is_active=False,
                expires_at=datetime.now(UTC),
                created_at=sample_api_key.created_at,
                created_by=sample_api_key.created_by,
            )

            # Execute
            result: DomainApiKey = await api_key_repository.update_api_key(domain_api_key)

            # Verify
            assert isinstance(result, DomainApiKey)
            mock_session.add.assert_called_once()
            mock_session.flush.assert_called_once()
            mock_session.refresh.assert_called_once()
            assert sample_api_key.name == "Updated Name"
            assert sample_api_key.scope == UserRole.ADMIN
            assert sample_api_key.is_active is False

        @pytest.mark.asyncio
        async def test_update_api_key_none_id_raises_error(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test update fails when API key ID is None."""
            domain_api_key: DomainApiKey = DomainApiKey(
                id=None,
                name="Test",
                scope=UserRole.USER,
                hashed_key=HashedApiKey.validate("hash"),
                is_active=True,
                created_at=datetime.now(UTC),
                created_by=uuid.uuid4(),
            )

            with pytest.raises(ValueError, match="API key ID cannot be None"):
                await api_key_repository.update_api_key(domain_api_key)

        @pytest.mark.asyncio
        async def test_update_api_key_not_found_raises_error(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test update fails when API key not found."""
            mock_session.execute.return_value.scalar_one_or_none.return_value = None

            domain_api_key: DomainApiKey = DomainApiKey(
                id=uuid.uuid4(),
                name="Test",
                scope=UserRole.USER,
                hashed_key=HashedApiKey.validate("hash"),
                is_active=True,
                created_at=datetime.now(UTC),
                created_by=uuid.uuid4(),
            )

            with pytest.raises(ValueError, match="API key not found"):
                await api_key_repository.update_api_key(domain_api_key)

    class TestCountApiKeysByUser:
        """Test cases for count_api_keys_by_user method."""

        @pytest.mark.asyncio
        async def test_count_api_keys_by_user_with_keys(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test counting active keys when user has keys."""
            created_by: uuid.UUID = uuid.uuid4()
            mock_result: Any = Mock()
            mock_result.scalar.return_value = 3
            mock_session.execute.return_value = mock_result

            result: int = await api_key_repository.count_api_keys_by_user(created_by)

            assert result == 3
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        async def test_count_api_keys_by_user_no_keys(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test counting active keys when user has no keys."""
            created_by: uuid.UUID = uuid.uuid4()
            mock_result: Any = Mock()
            mock_result.scalar.return_value = 0
            mock_session.execute.return_value = mock_result

            result: int = await api_key_repository.count_api_keys_by_user(created_by)

            assert result == 0

        @pytest.mark.asyncio
        async def test_count_api_keys_by_user_none_returns_zero(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test that None result is treated as zero."""
            created_by: uuid.UUID = uuid.uuid4()
            mock_result: Any = Mock()
            mock_result.scalar.return_value = None
            mock_session.execute.return_value = mock_result

            result: int = await api_key_repository.count_api_keys_by_user(created_by)

            assert result == 0

    class TestEdgeCases:
        """Test edge cases and error scenarios."""

        @pytest.mark.asyncio
        async def test_get_api_keys_with_orphaned_keys(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test retrieving API keys when user is deleted (orphaned keys)."""
            # Setup
            mock_result: Any = Mock()
            mock_result.all.return_value = [(sample_api_key, None)]  # User is None
            mock_session.execute.return_value = mock_result

            # Execute
            result: list[tuple[DomainApiKey, str | None]] = await api_key_repository.list_all_api_keys_with_usernames(
                0, 10
            )

            # Verify
            assert len(result) == 1
            api_key: DomainApiKey
            username: str | None
            api_key, username = result[0]
            assert isinstance(api_key, DomainApiKey)
            assert api_key.id == sample_api_key.id
            assert username is None

        @pytest.mark.asyncio
        async def test_deactivate_api_key_already_inactive(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test deactivating an already inactive API key."""
            # Setup
            sample_api_key.is_active = False
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: bool = await api_key_repository.deactivate_api_key(sample_api_key.id)

            # Verify
            assert result is True  # Should still return True
            assert sample_api_key.is_active is False
            mock_session.flush.assert_called_once()

        @pytest.mark.asyncio
        async def test_update_last_used_concurrent_access(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test last used update with potential concurrent access."""
            # Setup
            original_last_used: datetime | None = sample_api_key.last_used_at
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: bool = await api_key_repository.update_last_used(sample_api_key.id)

            # Verify that timestamps are updated
            assert result is True
            assert sample_api_key.last_used_at != original_last_used
