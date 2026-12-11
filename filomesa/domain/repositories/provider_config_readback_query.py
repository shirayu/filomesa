"""Narrow saved-provider query contract for readback-derived guidance."""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.identifiers import ProviderId


@runtime_checkable
class ProviderConfigReadbackQueryRepositoryInterface(Protocol):
    """Read only the saved configuration needed to produce readback guidance."""

    async def get_by_id(self, provider_id: ProviderId) -> ProviderConfig | None:
        """Get one saved provider configuration."""
        ...  # pragma: no cover
