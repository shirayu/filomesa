from typing import Protocol


class PasswordManagerInterface(Protocol):
    """Interface for password management operations."""

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash."""
        ...  # pragma: no cover
