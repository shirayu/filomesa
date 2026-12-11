"""Password domain service interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException


@runtime_checkable
class PasswordServiceInterface(Protocol):
    """Pure domain interface for password operations.

    This interface defines the contract for password-related operations
    without any implementation details. The actual implementation will
    be provided by the infrastructure layer.

    hash_password/verify_password are blocking (Argon2id); production async
    callers must not invoke them directly and instead go through
    PasswordHasherInterface, which offloads them off the event loop.
    """

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password.

        Args:
            password: The plain text password to hash

        Returns:
            The hashed password as a string
        """
        ...  # pragma: no cover

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash.

        Args:
            plain_password: The plain text password to verify
            hashed_password: The hashed password to verify against

        Returns:
            True if the password matches, False otherwise
        """
        ...  # pragma: no cover

    @staticmethod
    def is_strong_password(password: str) -> bool:
        """Check if password meets strength requirements.

        Args:
            password: The password to check

        Returns:
            True if password is strong enough, False otherwise
        """
        ...  # pragma: no cover


@runtime_checkable
class PasswordHasherInterface(Protocol):
    """Application-facing async port for blocking password hash/verify work.

    Infrastructure adapters implementing this port own bounded offload
    (concurrency admission, timeout, executor lifecycle) for the underlying
    blocking hash/verify primitive so production async callers never run
    Argon2id work on the event loop.
    """

    async def hash_password(self, password: str) -> str:
        """Hash a password without blocking the calling event loop."""
        ...  # pragma: no cover

    async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash without blocking the calling event loop."""
        ...  # pragma: no cover


class PasswordDomainService:
    """Domain service for password-related business rules.

    Contains pure business logic for password operations
    that don't belong to any specific entity. Strength checking is pure
    and stays synchronous; hashing/verification is delegated to the async
    PasswordHasherInterface port because the underlying primitive blocks.
    """

    def __init__(self, password_service: PasswordServiceInterface, password_hasher: PasswordHasherInterface):
        """Initialize with the sync strength-check service and async hasher port."""
        self._password_service = password_service
        self._password_hasher = password_hasher

    async def create_secure_password_hash(self, password: str) -> str:
        """Create a secure hash of the password with business rules applied.

        Args:
            password: The plain text password

        Returns:
            Hashed password

        Raises:
            AppException: If password doesn't meet requirements
        """
        if not self._password_service.is_strong_password(password):
            raise AppException(ValidationErrorCode.PASSWORD_WEAK)

        return await self._password_hasher.hash_password(password)

    async def authenticate_password(self, plain_password: str, hashed_password: str) -> bool:
        """Authenticate a password with business logic.

        Args:
            plain_password: The plain text password to verify
            hashed_password: The stored hash to verify against

        Returns:
            True if authentication successful, False otherwise
        """
        # Add any domain-specific authentication logic here
        return await self._password_hasher.verify_password(plain_password, hashed_password)
