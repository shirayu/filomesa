from typing import Protocol, runtime_checkable

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId


@runtime_checkable
class ApiKeyRepositoryInterface(Protocol):
    """Interface for API key repository operations.

    Note: Direct manipulation of ApiKey entities (create/delete) should be done
    through the User aggregate root via UserRepository.add_user_api_key() and
    UserRepository.remove_user_api_key().
    """

    async def get_api_key_by_id(self, api_key_id: ApiKeyId) -> ApiKey | None:
        """Get API key by ID and return domain entity for auth/admin paths."""
        ...  # pragma: no cover

    async def get_api_key_by_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> ApiKey | None:
        """Get an API key scoped to its owning creator."""
        ...  # pragma: no cover

    async def get_api_key_by_hash(self, hashed_key: HashedApiKey) -> ApiKey | None:
        """Get API key by its hash and return domain entity."""
        ...  # pragma: no cover

    async def list_api_keys_by_user(self, user_id: UserId, offset: int, limit: int) -> list[ApiKey]:
        """List API keys created by a specific user and return domain entities."""
        ...  # pragma: no cover

    async def list_all_api_keys(self, offset: int, limit: int) -> list[ApiKey]:
        """List all API keys (admin only) and return domain entities."""
        ...  # pragma: no cover

    async def update_api_key(self, api_key: ApiKey) -> ApiKey:
        """Update API key information and return updated domain entity."""
        ...  # pragma: no cover

    async def deactivate_api_key(self, api_key_id: ApiKeyId) -> bool:
        """Deactivate an API key for auth/admin paths."""
        ...  # pragma: no cover

    async def deactivate_api_key_by_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> bool:
        """Deactivate an API key scoped to its owning creator."""
        ...  # pragma: no cover

    async def count_api_keys_by_user(self, user_id: UserId) -> int:
        """Count API keys created by a specific user."""
        ...  # pragma: no cover

    async def update_last_used(self, api_key_id: ApiKeyId) -> bool:
        """Update the last used timestamp of an API key."""
        ...  # pragma: no cover

    async def list_api_keys_by_user_with_usernames(
        self, user_id: UserId, offset: int, limit: int
    ) -> list[tuple[ApiKey, str | None]]:
        """List API keys for a user along with the creator username."""
        ...  # pragma: no cover

    async def list_all_api_keys_with_usernames(self, offset: int, limit: int) -> list[tuple[ApiKey, str | None]]:
        """List all API keys along with creator usernames."""
        ...  # pragma: no cover


@runtime_checkable
class ApiKeyUserRevokerRepositoryInterface(Protocol):
    """Minimal interface for revoking every API key created by one user."""

    async def deactivate_all_for_user(self, user_id: UserId) -> None:
        """Deactivate every active API key created by the user."""
        ...  # pragma: no cover
