"""Encryption domain service interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.api_key import HashedApiKey, PlainApiKey


@runtime_checkable
class EncryptionServiceInterface(Protocol):
    """Pure domain interface for encryption operations.

    This interface defines the contract for encryption-related operations
    without any implementation details. The actual implementation will
    be provided by the infrastructure layer.
    """

    def generate_secure_key(self, length: int) -> str:
        """Generate a cryptographically secure random key.

        Args:
            length: The length of the key to generate

        Returns:
            A secure random key as a string
        """
        ...  # pragma: no cover

    def hash_api_key(self, api_key: PlainApiKey) -> HashedApiKey:
        """Create a secure hash of an API key for storage.

        Args:
            api_key: The API key to hash

        Returns:
            Hashed API key for secure storage
        """
        ...  # pragma: no cover

    def verify_api_key(self, plain_key: PlainApiKey, hashed_key: HashedApiKey) -> bool:
        """Verify an API key against its hash.

        Args:
            plain_key: The plain API key to verify
            hashed_key: The hashed key to verify against

        Returns:
            True if the keys match, False otherwise
        """
        ...  # pragma: no cover


class EncryptionDomainService:
    """Domain service for encryption-related business rules.

    Contains pure business logic for encryption operations
    that don't belong to any specific entity.
    """

    def __init__(self, encryption_service: EncryptionServiceInterface):
        """Initialize with encryption service implementation."""
        self._encryption_service = encryption_service

    def create_api_key_pair(self, length: int) -> tuple[PlainApiKey, HashedApiKey]:
        """Create an API key pair (plain key, hashed key) with business rules.

        Args:
            length: The length of the API key to generate

        Returns:
            Tuple of (plain_api_key, hashed_api_key)

        Raises:
            AppException: If generated key fails validation
        """
        plain_key_str = self._encryption_service.generate_secure_key(length)
        plain_key = PlainApiKey.validate(plain_key_str)
        hashed_key = self._encryption_service.hash_api_key(plain_key)

        return plain_key, hashed_key

    def hash_api_key(self, api_key: PlainApiKey) -> HashedApiKey:
        """Hash an API key for storage with business logic validation.

        Args:
            api_key: The API key to hash

        Returns:
            Hashed API key for secure storage
        """
        return self._encryption_service.hash_api_key(api_key)

    def authenticate_api_key(self, provided_key: PlainApiKey, stored_hash: HashedApiKey) -> bool:
        """Authenticate an API key with business logic.

        Args:
            provided_key: The API key provided by the client
            stored_hash: The stored hash to verify against

        Returns:
            True if authentication successful, False otherwise
        """
        return self._encryption_service.verify_api_key(provided_key, stored_hash)
