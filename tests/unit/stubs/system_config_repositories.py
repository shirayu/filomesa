"""Stub implementations for system config repository interfaces."""

from filomesa.domain.repositories.system_config_repository import SystemConfigRepositoryInterface
from filomesa.domain.value_objects.system_config import SystemConfig


class StubSystemConfigRepository(SystemConfigRepositoryInterface):
    """Stub implementation of SystemConfigRepositoryInterface for testing."""

    def __init__(self) -> None:
        """Initialize with no system config."""
        self._config: SystemConfig | None = None

    async def get(self) -> SystemConfig | None:
        """Get system configuration."""
        return self._config

    async def upsert(self, config: SystemConfig) -> SystemConfig:
        """Create or update system configuration."""
        self._config = config
        return config
