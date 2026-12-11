"""User setting command repository interface for write operations.

This interface provides user setting modification operations following CQRS pattern
and Interface Segregation Principle (ISP).
"""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.user_setting import UserSetting


@runtime_checkable
class UserSettingCommandRepositoryInterface(Protocol):
    """Interface for user setting write operations.

    This interface is designed for UseCases that need to modify setting data,
    following CQRS and ISP principles.
    """

    async def upsert(self, setting: UserSetting) -> UserSetting:
        """Create or update user setting."""
        ...  # pragma: no cover

    async def clear_default_model_for_provider(self, provider_id: ProviderId) -> None:
        """Clear selected models owned by a provider that is no longer active."""
        ...  # pragma: no cover
