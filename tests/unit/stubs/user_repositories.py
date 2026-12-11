"""Stub implementations for user repository interfaces."""

from datetime import datetime

from pydantic import EmailStr

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.domain.value_objects.user_role import UserRole

from .helpers import CallTracker


class StubUserRepository(UserRepositoryInterface):
    """Stub implementation of UserRepositoryInterface for testing."""

    def __init__(self) -> None:
        """Initialize with empty user storage."""
        self._users: dict[UserId, User] = {}
        self._passwords: dict[str, str] = {}  # username -> hashed_password

        # Call tracking
        self.create_user_calls = CallTracker()
        self.get_user_by_id_calls = CallTracker()
        self.get_user_by_id_for_update_calls = CallTracker()
        self.get_active_admins_for_update_calls = CallTracker()
        self.get_user_by_username_calls = CallTracker()
        self.get_user_by_email_calls = CallTracker()
        self.update_user_calls = CallTracker()
        self.delete_user_calls = CallTracker()
        self.list_users_calls = CallTracker()
        self.count_users_calls = CallTracker()
        self.get_user_with_password_hash_calls = CallTracker()
        self.get_user_with_password_hash_for_update_calls = CallTracker()
        self.add_user_api_key_calls = CallTracker()
        self.remove_user_api_key_calls = CallTracker()

    async def create_user(
        self,
        username: str,
        email: EmailStr | None,
        role: UserRole = UserRole.USER,
        expires_at: datetime | None = None,
    ) -> User:
        """Create a new user."""
        self.create_user_calls.record(username, email, role)
        import uuid

        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            username=username,
            email=email,
            role=role,
            is_active=True,
            created_at=datetime.now(),
            expires_at=expires_at,
        )
        self._users[user_id] = user
        return user

    async def list_expired_browser_check_users_for_update(self, *, now: datetime, limit: int) -> list[User]:
        """Return expired reserved users for cleanup tests."""
        users = [
            user
            for user in self._users.values()
            if user.username.startswith("browser-check-") and user.expires_at is not None and user.expires_at <= now
        ]
        return users[:limit]

    async def get_user_by_id(self, user_id: UserId) -> User | None:
        """Get user by ID."""
        self.get_user_by_id_calls.record(user_id)
        return self._users.get(user_id)

    async def get_user_by_id_for_update(self, user_id: UserId) -> User | None:
        """Get user by ID while simulating a transaction row lock."""
        self.get_user_by_id_for_update_calls.record(user_id)
        return self._users.get(user_id)

    async def get_active_admins_for_update(self) -> list[User]:
        """Get active administrators in ID order while simulating row locks."""
        self.get_active_admins_for_update_calls.record()
        return sorted(
            (user for user in self._users.values() if user.role is UserRole.ADMIN and user.is_active),
            key=lambda user: str(user.id),
        )

    async def get_user_by_username(self, username: str) -> User | None:
        """Get user by username."""
        self.get_user_by_username_calls.record(username)
        for user in self._users.values():
            if user.username == username:
                return user
        return None

    async def get_user_by_email(self, email: EmailStr) -> User | None:
        """Get user by email."""
        self.get_user_by_email_calls.record(email)
        for user in self._users.values():
            if user.email == email:
                return user
        return None

    async def update_user(self, user: User) -> User:
        """Update user information."""
        self.update_user_calls.record(user)
        if user.id is not None:
            self._users[user.id] = user
        return user

    async def delete_user(self, user_id: UserId) -> bool:
        """Delete user by ID."""
        self.delete_user_calls.record(user_id)
        if user_id in self._users:
            del self._users[user_id]
            return True
        return False

    async def list_users(self, offset: int, limit: int) -> list[User]:
        """List users with pagination."""
        self.list_users_calls.record(offset, limit)
        users = list(self._users.values())
        return users[offset : offset + limit]

    async def count_users(self) -> int:
        """Count total number of users."""
        self.count_users_calls.record()
        return len(self._users)

    async def get_user_with_password_hash(self, username: str) -> tuple[User, str] | None:
        """Get user by username with password hash for authentication."""
        self.get_user_with_password_hash_calls.record(username)
        user = await self.get_user_by_username(username)
        if user and username in self._passwords:
            return (user, self._passwords[username])
        return None

    async def get_user_with_password_hash_for_update(self, user_id: UserId) -> tuple[User, str] | None:
        """Get a user by ID with its password hash while simulating a row lock."""
        self.get_user_with_password_hash_for_update_calls.record(user_id)
        user = await self.get_user_by_id_for_update(user_id)
        if user and user.username in self._passwords:
            return (user, self._passwords[user.username])
        return None

    async def add_user_api_key(
        self,
        user_id: UserId,
        name: str,
        hashed_key: HashedApiKey,
        scope: UserRole,
        expires_at: datetime | None = None,
    ) -> ApiKey:
        """Add an API key to a user (aggregate root operation)."""
        self.add_user_api_key_calls.record(user_id, name, hashed_key, scope, expires_at)
        import uuid

        api_key = ApiKey(
            id=uuid.uuid4(),
            name=name,
            hashed_key=hashed_key,
            scope=scope,
            created_by=user_id,
            expires_at=expires_at,
            created_at=datetime.now(),
            is_active=True,
        )
        return api_key

    async def remove_user_api_key(self, user_id: UserId, api_key_id: ApiKeyId) -> bool:
        """Remove an API key from a user (aggregate root operation)."""
        self.remove_user_api_key_calls.record(user_id, api_key_id)
        # Simple stub - always returns True for testing
        return True

    def add_user(self, user: User, hashed_password: str | None = None) -> None:
        """Add a user to the stub storage for test setup."""
        if user.id is None:
            raise ValueError("User.id must be set when adding to StubUserRepository")
        self._users[user.id] = user
        if hashed_password is not None:
            self._passwords[user.username] = hashed_password


class StubLocalCredentialRepository(LocalCredentialRepositoryInterface):
    """Stub implementation of LocalCredentialRepositoryInterface for testing."""

    def __init__(self, user_repo: StubUserRepository) -> None:
        """Initialize with shared user repository storage."""
        self._user_repo = user_repo

        # Expose call trackers from underlying repository
        self.get_user_with_password_hash_calls = user_repo.get_user_with_password_hash_calls
        self.get_user_with_password_hash_for_update_calls = user_repo.get_user_with_password_hash_for_update_calls
        self.get_password_hash_for_update_calls = CallTracker()

    async def get_user_with_password_hash(self, username: str) -> tuple[User, str] | None:
        """Get user by username with password hash for authentication."""
        return await self._user_repo.get_user_with_password_hash(username)

    async def get_user_with_password_hash_for_update(self, user_id: UserId) -> tuple[User, str] | None:
        """Get a user by ID with its password hash while simulating a row lock."""
        return await self._user_repo.get_user_with_password_hash_for_update(user_id)

    async def get_password_hash_for_update(self, user_id: UserId) -> str | None:
        self.get_password_hash_for_update_calls.record(user_id)
        user = await self._user_repo.get_user_by_id_for_update(user_id)
        return self._user_repo._passwords.get(user.username) if user is not None else None

    async def create(self, user_id: UserId, password_hash: str, changed_at: datetime | None = None) -> None:
        user = await self._user_repo.get_user_by_id(user_id)
        if user is not None:
            self._user_repo._passwords[user.username] = password_hash

    async def replace_password(self, user_id: UserId, password_hash: str, changed_at: datetime) -> None:
        user = await self._user_repo.get_user_by_id(user_id)
        if user is None:
            raise ValueError("Local credential not found")
        self._user_repo._passwords[user.username] = password_hash


class StubUserByIdQueryRepository(UserByIdQueryRepositoryInterface):
    """Stub implementation of UserByIdQueryRepositoryInterface for testing."""

    def __init__(self, user_repo: StubUserRepository) -> None:
        """Initialize with shared user repository storage."""
        self._user_repo = user_repo

        # Expose call trackers from underlying repository
        self.get_user_by_id_calls = user_repo.get_user_by_id_calls
        self.get_user_by_id_for_update_calls = user_repo.get_user_by_id_for_update_calls
        self.get_active_admins_for_update_calls = user_repo.get_active_admins_for_update_calls

    async def get_user_by_id(self, user_id: UserId) -> User | None:
        """Get user by ID."""
        return await self._user_repo.get_user_by_id(user_id)

    async def get_user_by_id_for_update(self, user_id: UserId) -> User | None:
        """Get user by ID while simulating a transaction row lock."""
        return await self._user_repo.get_user_by_id_for_update(user_id)
