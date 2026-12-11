"""Stub implementations for API key repository interfaces."""

from datetime import datetime

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.repositories.api_key_repository import (
    ApiKeyRepositoryInterface,
    ApiKeyUserRevokerRepositoryInterface,
)
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId

from .helpers import CallTracker


class StubApiKeyRepository(ApiKeyRepositoryInterface, ApiKeyUserRevokerRepositoryInterface):
    """Stub implementation of ApiKeyRepositoryInterface for testing."""

    def __init__(self) -> None:
        """Initialize with empty API key storage."""
        self._api_keys: dict[ApiKeyId, ApiKey] = {}
        self._api_keys_by_hash: dict[HashedApiKey, ApiKey] = {}

        # Call tracking
        self.get_api_key_by_id_calls = CallTracker()
        self.get_api_key_by_owner_calls = CallTracker()
        self.get_api_key_by_hash_calls = CallTracker()
        self.list_api_keys_by_user_calls = CallTracker()
        self.list_all_api_keys_calls = CallTracker()
        self.update_api_key_calls = CallTracker()
        self.deactivate_api_key_calls = CallTracker()
        self.deactivate_api_key_by_owner_calls = CallTracker()
        self.deactivate_all_for_user_calls = CallTracker()
        self.count_api_keys_by_user_calls = CallTracker()
        self.update_last_used_calls = CallTracker()
        self.list_api_keys_by_user_with_usernames_calls = CallTracker()
        self.list_all_api_keys_with_usernames_calls = CallTracker()

    async def get_api_key_by_id(self, api_key_id: ApiKeyId) -> ApiKey | None:
        """Get API key by ID and return domain entity."""
        self.get_api_key_by_id_calls.record(api_key_id)
        return self._api_keys.get(api_key_id)

    async def get_api_key_by_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> ApiKey | None:
        """Get API key by ID scoped to a user."""
        self.get_api_key_by_owner_calls.record(user_id, api_key_id)
        api_key = self._api_keys.get(api_key_id)
        if api_key is None or api_key.created_by != user_id:
            return None
        return api_key

    async def get_api_key_by_hash(self, hashed_key: HashedApiKey) -> ApiKey | None:
        """Get API key by its hash and return domain entity."""
        self.get_api_key_by_hash_calls.record(hashed_key)
        return self._api_keys_by_hash.get(hashed_key)

    async def list_api_keys_by_user(self, user_id: UserId, offset: int, limit: int) -> list[ApiKey]:
        """List API keys created by a specific user and return domain entities."""
        self.list_api_keys_by_user_calls.record(user_id, offset, limit)
        user_keys = [key for key in self._api_keys.values() if key.created_by == user_id]
        return user_keys[offset : offset + limit]

    async def list_all_api_keys(self, offset: int, limit: int) -> list[ApiKey]:
        """List all API keys (admin only) and return domain entities."""
        self.list_all_api_keys_calls.record(offset, limit)
        all_keys = list(self._api_keys.values())
        return all_keys[offset : offset + limit]

    async def update_api_key(self, api_key: ApiKey) -> ApiKey:
        """Update API key information and return updated domain entity."""
        self.update_api_key_calls.record(api_key)
        if api_key.id is not None:
            self._api_keys[api_key.id] = api_key
            if api_key.hashed_key is not None:
                self._api_keys_by_hash[api_key.hashed_key] = api_key
        return api_key

    async def deactivate_api_key(self, api_key_id: ApiKeyId) -> bool:
        """Deactivate an API key."""
        self.deactivate_api_key_calls.record(api_key_id)
        api_key = self._api_keys.get(api_key_id)
        if api_key:
            api_key.is_active = False
            self._api_keys[api_key_id] = api_key
            return True
        return False

    async def deactivate_api_key_by_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> bool:
        """Deactivate an API key scoped to a user."""
        self.deactivate_api_key_by_owner_calls.record(user_id, api_key_id)
        api_key = self._api_keys.get(api_key_id)
        if api_key and api_key.created_by == user_id:
            api_key.is_active = False
            self._api_keys[api_key_id] = api_key
            return True
        return False

    async def deactivate_all_for_user(self, user_id: UserId) -> None:
        """Deactivate all API keys created by the specified user."""
        self.deactivate_all_for_user_calls.record(user_id)
        for api_key_id, api_key in self._api_keys.items():
            if api_key.created_by == user_id:
                api_key.is_active = False
                self._api_keys[api_key_id] = api_key

    async def count_api_keys_by_user(self, user_id: UserId) -> int:
        """Count API keys created by a specific user."""
        self.count_api_keys_by_user_calls.record(user_id)
        return sum(1 for key in self._api_keys.values() if key.created_by == user_id)

    async def update_last_used(self, api_key_id: ApiKeyId) -> bool:
        """Update the last used timestamp of an API key."""
        self.update_last_used_calls.record(api_key_id)
        api_key = self._api_keys.get(api_key_id)
        if api_key:
            api_key.last_used_at = datetime.now()
            self._api_keys[api_key_id] = api_key
            return True
        return False

    async def list_api_keys_by_user_with_usernames(
        self, user_id: UserId, offset: int, limit: int
    ) -> list[tuple[ApiKey, str | None]]:
        """List API keys for a user along with the creator username."""
        self.list_api_keys_by_user_with_usernames_calls.record(user_id, offset, limit)
        user_keys = [key for key in self._api_keys.values() if key.created_by == user_id]
        # For stub, return username as None (username lookup not implemented in stub)
        result: list[tuple[ApiKey, str | None]] = [(key, None) for key in user_keys[offset : offset + limit]]
        return result

    async def list_all_api_keys_with_usernames(self, offset: int, limit: int) -> list[tuple[ApiKey, str | None]]:
        """List all API keys along with creator usernames."""
        self.list_all_api_keys_with_usernames_calls.record(offset, limit)
        all_keys = list(self._api_keys.values())
        # For stub, return username as None (username lookup not implemented in stub)
        result: list[tuple[ApiKey, str | None]] = [(key, None) for key in all_keys[offset : offset + limit]]
        return result

    def add_api_key(self, api_key: ApiKey) -> None:
        """Add an API key to the stub storage (test helper method)."""
        if api_key.id is not None:
            self._api_keys[api_key.id] = api_key
        if api_key.hashed_key is not None:
            self._api_keys_by_hash[api_key.hashed_key] = api_key
