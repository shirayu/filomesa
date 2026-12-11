"""Port for the process-local provider model-list cache."""

from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.provider_model import ProviderModel

type ProviderModelListFetcher = Callable[[], Awaitable[list[ProviderModel]]]


class ProviderModelListGeneration(BaseModel):
    """Opaque cache generation used to reject mixed provider snapshots."""

    model_config = ConfigDict(frozen=True)

    value: int = Field(ge=0)


class ProviderModelListSnapshot(BaseModel):
    """Raw provider models tied to the generation that produced them."""

    model_config = ConfigDict(frozen=True)

    generation: ProviderModelListGeneration
    models: tuple[ProviderModel, ...]


class ProviderModelListCacheInvalidatedError(Exception):
    """Signal that a provider changed while a cached fetch was in flight."""


@runtime_checkable
class ProviderModelListCacheInterface(Protocol):
    """Cache raw provider model lists without owning model qualification."""

    async def get_or_fetch(
        self,
        provider_id: ProviderId,
        fetcher: ProviderModelListFetcher,
    ) -> ProviderModelListSnapshot:
        """Return a fresh list or join the provider's current single-flight fetch."""
        ...  # pragma: no cover

    def ensure_current(self, provider_id: ProviderId, generation: ProviderModelListGeneration) -> None:
        """Reject a result when provider mutation advanced its generation."""
        ...  # pragma: no cover

    def invalidate(self, provider_id: ProviderId) -> None:
        """Drop cached and in-flight results for a provider generation."""
        ...  # pragma: no cover


__all__ = [
    "ProviderModelListCacheInterface",
    "ProviderModelListCacheInvalidatedError",
    "ProviderModelListFetcher",
    "ProviderModelListGeneration",
    "ProviderModelListSnapshot",
]
