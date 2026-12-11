"""User by ID query repository interface.

This interface provides a minimal query interface for getting user by ID,
following Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId


@runtime_checkable
class UserByIdQueryRepositoryInterface(Protocol):
    """Interface for user by ID query operation.

    This minimal interface is designed for UseCases that only need to get user by ID,
    following ISP to reduce unnecessary dependencies.
    """

    async def get_user_by_id(self, user_id: UserId) -> User | None:
        """Get user by ID."""
        ...  # pragma: no cover

    async def get_user_by_id_for_update(self, user_id: UserId) -> User | None:
        """Get user by ID and lock the user row for the current transaction."""
        ...  # pragma: no cover
