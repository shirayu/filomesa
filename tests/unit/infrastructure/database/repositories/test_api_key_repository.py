"""Tests for API Key Repository."""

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

    class TestGetApiKeyById:
        """Test cases for get_api_key_by_id method."""

        @pytest.mark.asyncio
        async def test_get_api_key_by_id_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test successful API key retrieval by ID."""
            # Setup
            api_key_id: uuid.UUID = uuid.uuid4()
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: DomainApiKey | None = await api_key_repository.get_api_key_by_id(api_key_id)

            # Verify
            assert isinstance(result, DomainApiKey)
            assert result.id == sample_api_key.id
            assert result.name == sample_api_key.name
            assert result.hashed_key == HashedApiKey.validate(sample_api_key.key_hash)
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        async def test_get_api_key_by_id_not_found(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test API key retrieval by ID when key not found."""
            # Setup
            api_key_id: uuid.UUID = uuid.uuid4()
            mock_session.execute.return_value.scalar_one_or_none.return_value = None

            # Execute
            result: DomainApiKey | None = await api_key_repository.get_api_key_by_id(api_key_id)

            # Verify
            assert result is None
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        async def test_get_api_key_by_id_includes_inactive(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test that get_api_key_by_id returns inactive keys (unlike get_api_key_by_hash)."""
            # Setup
            sample_api_key.is_active = False
            api_key_id: uuid.UUID = uuid.uuid4()
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: DomainApiKey | None = await api_key_repository.get_api_key_by_id(api_key_id)

            # Verify
            assert isinstance(result, DomainApiKey)
            assert result.id == sample_api_key.id
            assert result.is_active is False

    class TestGetApiKeyByHash:
        """Test cases for get_api_key_by_hash method."""

        @pytest.mark.asyncio
        async def test_get_api_key_by_hash_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test successful API key retrieval by hash."""
            # Setup
            key_hash: str = "hashed_key_value"
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: DomainApiKey | None = await api_key_repository.get_api_key_by_hash(HashedApiKey.validate(key_hash))

            # Verify
            assert isinstance(result, DomainApiKey)
            assert result.id == sample_api_key.id
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        async def test_get_api_key_by_hash_not_found(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test API key retrieval when key not found."""
            # Setup
            key_hash: str = "nonexistent_hash"
            mock_session.execute.return_value.scalar_one_or_none.return_value = None

            # Execute
            result: DomainApiKey | None = await api_key_repository.get_api_key_by_hash(HashedApiKey.validate(key_hash))

            # Verify
            assert result is None
            mock_session.execute.assert_called_once()

        @pytest.mark.asyncio
        async def test_get_api_key_by_hash_inactive_key(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test that inactive keys are not returned."""
            # Setup
            sample_api_key.is_active = False
            mock_session.execute.return_value.scalar_one_or_none.return_value = None  # Simulates WHERE is_active filter

            # Execute
            result: DomainApiKey | None = await api_key_repository.get_api_key_by_hash(HashedApiKey.validate("hash"))

            # Verify
            assert result is None

    class TestListApiKeysWithUsernames:
        """Test cases for listing API keys with associated usernames."""

        @pytest.mark.asyncio
        async def test_list_api_keys_by_user_with_usernames(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
            sample_user: InfraUser,
        ) -> None:
            """Test retrieving API keys for specific user with usernames."""
            mock_result: Any = Mock()
            mock_result.all.return_value = [(sample_api_key, sample_user)]
            mock_session.execute.return_value = mock_result

            result: list[
                tuple[DomainApiKey, str | None]
            ] = await api_key_repository.list_api_keys_by_user_with_usernames(sample_api_key.created_by, 0, 10)

            assert len(result) == 1
            api_key: DomainApiKey
            username: str | None
            api_key, username = result[0]
            assert isinstance(api_key, DomainApiKey)
            assert api_key.id == sample_api_key.id
            assert username == sample_user.username

        @pytest.mark.asyncio
        async def test_list_all_api_keys_with_usernames(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
            sample_user: InfraUser,
        ) -> None:
            """Test retrieving all API keys with usernames."""
            mock_result: Any = Mock()
            mock_result.all.return_value = [(sample_api_key, sample_user)]
            mock_session.execute.return_value = mock_result

            result: list[tuple[DomainApiKey, str | None]] = await api_key_repository.list_all_api_keys_with_usernames(
                0, 10
            )

            assert len(result) == 1
            api_key: DomainApiKey
            username: str | None
            api_key, username = result[0]
            assert isinstance(api_key, DomainApiKey)
            assert username == sample_user.username

        @pytest.mark.asyncio
        async def test_list_api_keys_with_usernames_empty(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test retrieving API keys returns empty list when none exist."""
            mock_result: Any = Mock()
            mock_result.all.return_value = []
            mock_session.execute.return_value = mock_result

            result: list[
                tuple[DomainApiKey, str | None]
            ] = await api_key_repository.list_api_keys_by_user_with_usernames(uuid.uuid4(), 0, 10)

            assert result == []

    class TestUpdateLastUsed:
        """Test cases for update_last_used method."""

        @pytest.mark.asyncio
        async def test_update_last_used_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test successful last used timestamp update."""
            # Setup
            api_key_id: uuid.UUID = sample_api_key.id
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: bool = await api_key_repository.update_last_used(api_key_id)

            # Verify
            assert result is True
            mock_session.execute.assert_called_once()
            mock_session.flush.assert_called_once()
            assert sample_api_key.last_used_at is not None

        @pytest.mark.asyncio
        async def test_update_last_used_not_found(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test last used update when API key not found."""
            # Setup
            api_key_id: uuid.UUID = uuid.uuid4()
            mock_session.execute.return_value.scalar_one_or_none.return_value = None

            # Execute
            result: bool = await api_key_repository.update_last_used(api_key_id)

            # Verify
            assert result is False
            mock_session.execute.assert_called_once()
            mock_session.flush.assert_not_called()  # Should not flush if key not found

    class TestDeactivateApiKey:
        """Test cases for deactivate_api_key method."""

        @pytest.mark.asyncio
        async def test_deactivate_api_key_success(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
            sample_api_key: InfraApiKey,
        ) -> None:
            """Test successful API key deactivation."""
            # Setup
            api_key_id: uuid.UUID = sample_api_key.id
            mock_session.execute.return_value.scalar_one_or_none.return_value = sample_api_key

            # Execute
            result: bool = await api_key_repository.deactivate_api_key(api_key_id)

            # Verify
            assert result is True
            assert sample_api_key.is_active is False
            mock_session.execute.assert_called_once()
            mock_session.flush.assert_called_once()

        @pytest.mark.asyncio
        async def test_deactivate_api_key_not_found(
            self,
            api_key_repository: ApiKeyRepository,
            mock_session: AsyncMock,
        ) -> None:
            """Test API key deactivation when key not found."""
            # Setup
            api_key_id: uuid.UUID = uuid.uuid4()
            mock_session.execute.return_value.scalar_one_or_none.return_value = None

            # Execute
            result: bool = await api_key_repository.deactivate_api_key(api_key_id)

            # Verify
            assert result is False
            mock_session.execute.assert_called_once()
            mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_deactivate_all_for_user_updates_only_active_owned_keys(
        self,
        api_key_repository: ApiKeyRepository,
        mock_session: AsyncMock,
    ) -> None:
        user_id = uuid.uuid4()

        await api_key_repository.deactivate_all_for_user(user_id)

        statement = mock_session.execute.await_args.args[0]
        sql = str(statement.compile(compile_kwargs={"literal_binds": True}))
        assert sql == (
            f"UPDATE api_keys SET is_active=false WHERE api_keys.created_by = '{user_id.hex}' "
            "AND api_keys.is_active IS true"
        )
