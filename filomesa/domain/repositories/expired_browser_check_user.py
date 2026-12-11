"""Repository contract for expired execution-scoped users."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId


@runtime_checkable
class ExpiredBrowserCheckUserRepositoryInterface(Protocol):
    """Persistence operations owned by expired browser-check cleanup."""

    async def list_expired_browser_check_users_for_update(
        self, *, now: datetime, limit: int
    ) -> list[User]: ...  # pragma: no cover

    async def delete_user(self, user_id: UserId) -> bool: ...  # pragma: no cover
