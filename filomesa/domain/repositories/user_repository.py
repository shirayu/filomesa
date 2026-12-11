from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import EmailStr

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.domain.value_objects.user_role import UserRole


@runtime_checkable
class UserRepositoryInterface(Protocol):
    """Interface for user repository operations."""

    async def create_user(
        self,
        username: str,
        email: EmailStr | None,
        role: UserRole = UserRole.USER,
        expires_at: datetime | None = None,
    ) -> User:
        """Create a new user."""
        ...  # pragma: no cover

    async def list_expired_browser_check_users_for_update(self, *, now: datetime, limit: int) -> list[User]:
        """List expired reserved check users while locking their rows."""
        ...  # pragma: no cover

    async def get_user_by_id(self, user_id: UserId) -> User | None:
        """Get user by ID."""
        ...  # pragma: no cover

    async def get_user_by_id_for_update(self, user_id: UserId) -> User | None:
        """Get user by ID and lock the user row for the current transaction."""
        ...  # pragma: no cover

    async def get_active_admins_for_update(self) -> list[User]:
        """Get all active administrators in ID order and lock their rows."""
        ...  # pragma: no cover

    async def get_user_by_username(self, username: str) -> User | None:
        """Get user by username."""
        ...  # pragma: no cover

    async def get_user_by_email(self, email: EmailStr) -> User | None:
        """Get user by email."""
        ...  # pragma: no cover

    async def update_user(self, user: User) -> User:
        """Update user profile and authorization fields."""
        ...  # pragma: no cover

    async def delete_user(self, user_id: UserId) -> bool:
        """Delete user by ID."""
        ...  # pragma: no cover

    async def list_users(self, offset: int, limit: int) -> list[User]:
        """List users with pagination."""
        ...  # pragma: no cover

    async def count_users(self) -> int:
        """Count total number of users."""
        ...  # pragma: no cover

    async def add_user_api_key(
        self,
        user_id: UserId,
        name: str,
        hashed_key: HashedApiKey,
        scope: UserRole,
        expires_at: datetime | None = None,
    ) -> ApiKey:
        """Add an API key to a user (aggregate root operation).

        Args:
            user_id: ID of the user (aggregate root)
            name: Name for the API key
            hashed_key: Hashed API key value
            scope: Scope/role for the API key
            expires_at: Optional expiration datetime

        Returns:
            Created API key entity
        """
        ...  # pragma: no cover

    async def remove_user_api_key(self, user_id: UserId, api_key_id: ApiKeyId) -> bool:
        """Remove an API key from a user (aggregate root operation).

        Args:
            user_id: ID of the user (aggregate root)
            api_key_id: ID of the API key to remove

        Returns:
            True if deletion successful, False otherwise
        """
        ...  # pragma: no cover
