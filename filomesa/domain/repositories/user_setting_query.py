"""User setting query repository interface for read-only operations.

This interface provides user setting query operations following CQRS pattern
and Interface Segregation Principle (ISP).
"""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_setting import UserSetting


class UserSettingReadResult(BaseModel):
    """Result of reading persisted user settings."""

    model_config = ConfigDict(frozen=True)

    setting: UserSetting


@runtime_checkable
class UserSettingQueryRepositoryInterface(Protocol):
    """Interface for user setting read-only operations.

    This interface is designed for UseCases that only need to query setting data
    without modifying it, following CQRS and ISP principles.
    """

    async def get_by_user_id(self, user_id: UserId) -> UserSettingReadResult | None:
        """Get user setting by user ID."""
        ...  # pragma: no cover

    async def get_by_user_ids(self, user_ids: Sequence[UserId]) -> dict[UserId, UserSettingReadResult]:
        """Return stored settings for a batch of users."""
        ...  # pragma: no cover
