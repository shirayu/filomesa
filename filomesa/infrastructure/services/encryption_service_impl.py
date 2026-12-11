"""Concrete implementation of encryption service."""

import hashlib
import secrets

from filomesa.domain.services.encryption_service import EncryptionServiceInterface
from filomesa.domain.value_objects.api_key import HashedApiKey, PlainApiKey


class EncryptionServiceImpl(EncryptionServiceInterface):
    """Concrete implementation of encryption service using standard cryptographic libraries."""

    def generate_secure_key(self, length: int) -> str:
        """Generate a cryptographically secure random key.

        Args:
            length: The length of the key to generate

        Returns:
            A secure random key as a string
        """
        # Generate secure random bytes and encode as URL-safe base64
        secure_key = secrets.token_urlsafe(length)
        # Prefix with "ak_" for API key identification
        return f"ak_{secure_key}"

    def hash_api_key(self, api_key: PlainApiKey) -> HashedApiKey:
        """Create a secure hash of an API key for storage.

        Args:
            api_key: The API key to hash

        Returns:
            Hashed API key for secure storage using SHA-256
        """
        hashed = hashlib.sha256(api_key.encode()).hexdigest()
        return HashedApiKey.validate(hashed)

    def verify_api_key(self, plain_key: PlainApiKey, hashed_key: HashedApiKey) -> bool:
        """Verify an API key against its hash.

        Args:
            plain_key: The plain API key to verify
            hashed_key: The hashed key to verify against

        Returns:
            True if the keys match, False otherwise
        """
        # Hash the provided plain key and compare with stored hash
        computed_hash = self.hash_api_key(plain_key)
        return secrets.compare_digest(str(computed_hash), str(hashed_key))
