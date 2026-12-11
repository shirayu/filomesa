"""Stub implementations for other service interfaces."""

from filomesa.domain.services.encryption_service import EncryptionServiceInterface
from filomesa.domain.value_objects.api_key import HashedApiKey, PlainApiKey

from .helpers import CallTracker


class StubEncryptionService(EncryptionServiceInterface):
    """Stub implementation of EncryptionServiceInterface for testing."""

    def __init__(self) -> None:
        """Initialize call trackers."""
        self.generate_secure_key_calls = CallTracker()
        self.hash_api_key_calls = CallTracker()
        self.verify_api_key_calls = CallTracker()

    def generate_secure_key(self, length: int) -> str:
        """Generate a secure random key (stub implementation)."""
        self.generate_secure_key_calls.record(length)
        # Generate a key with 'x' characters to match the requested length
        return "x" * length

    def hash_api_key(self, api_key: PlainApiKey) -> HashedApiKey:
        """Hash an API key (stub implementation)."""
        self.hash_api_key_calls.record(api_key)
        return HashedApiKey.validate(f"hashed_{api_key}")

    def verify_api_key(self, plain_key: PlainApiKey, hashed_key: HashedApiKey) -> bool:
        """Verify an API key against its hash (stub implementation)."""
        self.verify_api_key_calls.record(plain_key, hashed_key)
        expected_hash = f"hashed_{plain_key}"
        return str(hashed_key) == expected_hash
