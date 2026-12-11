"""Persistence contract for local password credentials."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId


# lint: uow-exempt - Narrow authentication query view of the UoW-registered local credential repository.
@runtime_checkable
class LocalCredentialAuthenticationQueryInterface(Protocol):
    """Authenticate local passwords without exposing hashes on User."""

    async def get_user_with_password_hash(self, username: str) -> tuple[User, str] | None: ...  # pragma: no cover


# lint: uow-exempt - Narrow mutation query view of the UoW-registered local credential repository.
@runtime_checkable
class LocalCredentialQueryInterface(Protocol):
    """Read a credential while holding its row lock for mutation workflows."""

    async def get_password_hash_for_update(self, user_id: UserId) -> str | None: ...  # pragma: no cover


# lint: uow-exempt - Narrow create view of the UoW-registered local credential repository.
@runtime_checkable
class LocalCredentialCreateInterface(Protocol):
    """Create one local credential with its owning user."""

    async def create(
        self, user_id: UserId, password_hash: str, changed_at: datetime | None = None
    ) -> None: ...  # pragma: no cover


# lint: uow-exempt - Narrow command view of the UoW-registered local credential repository.
@runtime_checkable
class LocalCredentialCommandInterface(Protocol):
    """Replace local password credentials."""

    async def replace_password(
        self, user_id: UserId, password_hash: str, changed_at: datetime
    ) -> None: ...  # pragma: no cover


@runtime_checkable
# lint: uow-exempt - Narrow create-and-replace view used by user creation and password reset flows.
class LocalCredentialMutationInterface(
    LocalCredentialCreateInterface,
    LocalCredentialCommandInterface,
    Protocol,
):
    """Create or replace credentials as part of user mutation workflows."""


@runtime_checkable
class LocalCredentialRepositoryInterface(
    LocalCredentialAuthenticationQueryInterface,
    LocalCredentialQueryInterface,
    LocalCredentialMutationInterface,
    Protocol,
):
    """Full local credential contract registered on the unit of work."""
