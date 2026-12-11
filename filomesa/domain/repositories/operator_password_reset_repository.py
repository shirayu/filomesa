"""Operator-only local password reset repository contract."""

from enum import StrEnum
from typing import Protocol, runtime_checkable


class OperatorPasswordResetOutcome(StrEnum):
    """Closed result vocabulary returned by the database reset operation."""

    OK = "ok"
    USER_NOT_FOUND = "user-not-found"
    CREDENTIAL_NOT_FOUND = "credential-not-found"


@runtime_checkable
class OperatorPasswordResetRepositoryInterface(Protocol):
    """Invoke the database-owned operator password reset operation."""

    async def reset_password(self, *, username: str, password_hash: str) -> OperatorPasswordResetOutcome:
        """Replace one user's local password hash and revoke that user's sessions atomically."""
        ...  # pragma: no cover


__all__ = ["OperatorPasswordResetOutcome", "OperatorPasswordResetRepositoryInterface"]
