from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.system_config import SystemConfig


@runtime_checkable
class SystemConfigRepositoryInterface(Protocol):
    """Interface for system configuration repository operations.

    This interface defines operations for persisting and retrieving
    system configuration. Implementation will be provided by the infrastructure layer.
    """

    async def get(self) -> SystemConfig | None:
        """Get system configuration.

        Returns:
            SystemConfig if found, None otherwise
        """
        ...  # pragma: no cover

    async def upsert(self, config: SystemConfig) -> SystemConfig:
        """Create or update system configuration.

        Args:
            config: System configuration entity

        Returns:
            Updated system configuration
        """
        ...  # pragma: no cover
