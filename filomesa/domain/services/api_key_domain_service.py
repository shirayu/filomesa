from datetime import datetime

from filomesa.domain.constants import ApiKeySettings
from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import HashedApiKey, PlainApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.domain.value_objects.user_role import UserRole


class ApiKeyDomainService:
    def __init__(
        self,
        api_key_repository: ApiKeyRepositoryInterface,
        user_repository: UserRepositoryInterface,
        encryption_service: EncryptionDomainService,
    ):
        """Initialize with repository and encryption service."""
        self._repository = api_key_repository
        self._user_repository = user_repository
        self._encryption = encryption_service

    async def create_api_key(
        self,
        name: str,
        scope: UserRole,
        created_by: UserId,
        expires_at: datetime | None = None,
        max_keys_per_user: int | None = None,
    ) -> tuple[PlainApiKey, ApiKey]:
        """Create a new API key with business rules validation.

        Args:
            name: Name for the API key
            scope: Scope/role for the API key
            created_by: ID of the user creating the key
            expires_at: Optional expiration datetime
            max_keys_per_user: Maximum keys allowed per user

        Returns:
            Tuple of (plain_api_key, api_key_entity)

        Raises:
            AppException: If business rules are violated
        """
        validated_name = self._validate_api_key_name(name)

        # Check user limit using entity validation
        user_key_count = await self._repository.count_api_keys_by_user(created_by)
        self._validate_user_key_limit(
            current_count=user_key_count,
            max_keys=max_keys_per_user or ApiKeySettings.MAX_KEYS_PER_USER,
        )

        # Generate secure API key pair
        plain_key, hashed_key = self._encryption.create_api_key_pair(ApiKeySettings.KEY_LENGTH)

        # Persist via User aggregate root
        hashed_value = self._ensure_hashed_key(hashed_key)

        saved_key = await self._user_repository.add_user_api_key(
            user_id=created_by,
            name=validated_name,
            hashed_key=hashed_value,
            scope=scope,
            expires_at=expires_at,
        )

        return plain_key, saved_key

    async def get_api_keys_by_user_with_usernames(
        self, user_id: UserId, offset: int, limit: int
    ) -> list[tuple[ApiKey, str | None]]:
        """Get API keys and usernames for a specific user with pagination."""
        return await self._repository.list_api_keys_by_user_with_usernames(user_id, offset, limit)

    async def get_all_api_keys_with_usernames(self, offset: int, limit: int) -> list[tuple[ApiKey, str | None]]:
        """Get all API keys with pagination, including creator usernames."""
        return await self._repository.list_all_api_keys_with_usernames(offset, limit)

    async def deactivate_api_key(self, api_key_id: ApiKeyId, user_id: UserId) -> bool:
        """Deactivate an API key with ownership validation.

        Args:
            api_key_id: ID of the API key to deactivate
            user_id: ID of the user requesting deactivation

        Returns:
            True if deactivation successful, False otherwise
        """
        domain_key = await self._repository.get_api_key_by_owner(user_id, api_key_id)
        if not domain_key:
            return False

        return await self._repository.deactivate_api_key_by_owner(user_id, api_key_id)

    async def authenticate_api_key(self, provided_key: str) -> ApiKey | None:
        """Authenticate an API key and return the entity if valid.

        Args:
            provided_key: The plain API key provided by client

        Returns:
            API key entity if authentication successful, None otherwise
        """
        try:
            plain_key = PlainApiKey.validate(provided_key)
        except AppException:
            return None

        # Hash the provided key using the public method
        hashed_key = self._encryption.hash_api_key(plain_key)

        # Find the key in repository
        domain_key = await self._repository.get_api_key_by_hash(hashed_key)
        if not domain_key:
            return None

        # Check if key is valid
        if not domain_key.is_valid():
            return None

        # Update last used timestamp
        if domain_key.id is None:
            raise AppException(AuthErrorCode.API_KEY_INVALID, "API key identifier missing for update")

        await self._repository.update_last_used(domain_key.id)
        domain_key.update_last_used()

        return domain_key

    def _validate_api_key_name(self, name: str) -> str:
        try:
            return ApiKey.validate_name(name)
        except ValueError as exc:
            message = str(exc)
            code = (
                AuthErrorCode.API_KEY_NAME_REQUIRED if "cannot be empty" in message else AuthErrorCode.API_KEY_INVALID
            )
            raise AppException(code, message) from exc

    def _validate_user_key_limit(self, current_count: int, max_keys: int) -> None:
        try:
            ApiKey.validate_user_key_limit(current_count, max_keys)
        except ValueError as exc:
            raise AppException(AuthErrorCode.API_KEY_LIMIT_EXCEEDED, str(exc)) from exc

    def _ensure_hashed_key(self, hashed_key: HashedApiKey | None) -> HashedApiKey:
        if hashed_key is None:
            raise AppException(AuthErrorCode.API_KEY_INVALID, "Failed to generate API key hash")
        return hashed_key
