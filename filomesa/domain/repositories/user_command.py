"""User command repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.user import User


@runtime_checkable
class UserCommandRepositoryInterface(Protocol):
    """Minimal write interface for user mutations."""

    async def update_user(self, user: User) -> User:
        """Update user information."""
        ...  # pragma: no cover
