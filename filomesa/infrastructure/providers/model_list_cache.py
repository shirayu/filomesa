"""Process-local TTL and single-flight cache for provider model lists."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_model_list_cache import (
    ProviderModelListCacheInterface,
    ProviderModelListCacheInvalidatedError,
    ProviderModelListFetcher,
    ProviderModelListGeneration,
    ProviderModelListSnapshot,
)
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.infrastructure.async_task_observer import await_observed_future, ensure_observed_future
from filomesa.infrastructure.config.provider_defaults import (
    PROVIDER_MODEL_LIST_FAILURE_COOLDOWN_SECONDS,
    PROVIDER_MODEL_LIST_TTL_SECONDS,
)


class _Flight(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    generation: ProviderModelListGeneration
    task: asyncio.Future[ProviderModelListSnapshot]


class _Entry(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    generation: int = 0
    models: tuple[ProviderModel, ...] | None = None
    expires_at: float = 0.0
    failure: AppException | None = None
    failure_until: float = 0.0
    flight: _Flight | None = None


class ProviderModelListCache(ProviderModelListCacheInterface):
    """Share raw model discovery results for the lifetime of one process.

    A failed refresh never serves an expired success. It is retained only as a
    short-lived failure result so repeated requests do not immediately repeat a
    dead provider call. Provider mutation owners call ``invalidate`` before
    publishing a new registry generation.
    """

    def __init__(
        self,
        *,
        ttl_seconds: float = PROVIDER_MODEL_LIST_TTL_SECONDS,
        failure_cooldown_seconds: float = PROVIDER_MODEL_LIST_FAILURE_COOLDOWN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "ttl_seconds must be positive")
        if failure_cooldown_seconds <= 0:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "failure_cooldown_seconds must be positive")
        self._ttl_seconds = ttl_seconds
        self._failure_cooldown_seconds = failure_cooldown_seconds
        self._clock = clock
        self._entries: dict[ProviderId, _Entry] = {}

    async def get_or_fetch(
        self,
        provider_id: ProviderId,
        fetcher: ProviderModelListFetcher,
    ) -> ProviderModelListSnapshot:
        """Return a fresh result, join a current producer, or start one."""
        entry = self._entries.setdefault(provider_id, _Entry())
        now = self._clock()
        if entry.models is not None and entry.expires_at > now:
            return ProviderModelListSnapshot(
                generation=ProviderModelListGeneration(value=entry.generation),
                models=entry.models,
            )
        if entry.failure is not None and entry.failure_until > now:
            raise entry.failure

        flight = entry.flight
        if flight is None:
            task = ensure_observed_future(self._produce(entry, fetcher))
            flight = _Flight(
                generation=ProviderModelListGeneration(value=entry.generation),
                task=task,
            )
            entry.flight = flight

        try:
            # The provider adapter owns its request timeout. Shield keeps a
            # cancelled waiter from cancelling the shared producer.
            snapshot = await await_observed_future(flight.task)
            self.ensure_current(provider_id, snapshot.generation)
            return snapshot
        except ProviderModelListCacheInvalidatedError:
            raise
        except asyncio.CancelledError:
            if flight.generation.value != entry.generation:
                raise ProviderModelListCacheInvalidatedError from None
            raise

    def ensure_current(self, provider_id: ProviderId, generation: ProviderModelListGeneration) -> None:
        """Reject a snapshot after mutation advances the provider generation."""
        entry = self._entries.get(provider_id)
        if entry is None or generation.value != entry.generation:
            raise ProviderModelListCacheInvalidatedError

    def invalidate(self, provider_id: ProviderId) -> None:
        """Advance a provider generation and cancel its obsolete producer."""
        entry = self._entries.setdefault(provider_id, _Entry())
        entry.generation += 1
        entry.models = None
        entry.expires_at = 0.0
        entry.failure = None
        entry.failure_until = 0.0
        if entry.flight is not None and not entry.flight.task.done():
            entry.flight.task.cancel()
        entry.flight = None

    async def _produce(
        self,
        entry: _Entry,
        fetcher: ProviderModelListFetcher,
    ) -> ProviderModelListSnapshot:
        generation = entry.generation
        try:
            models = await fetcher()
            if generation != entry.generation:
                raise ProviderModelListCacheInvalidatedError
            entry.models = tuple(models)
            entry.expires_at = self._clock() + self._ttl_seconds
            entry.failure = None
            entry.failure_until = 0.0
            return ProviderModelListSnapshot(
                generation=ProviderModelListGeneration(value=generation),
                models=tuple(models),
            )
        except AppException as exc:
            if generation == entry.generation:
                entry.models = None
                entry.expires_at = 0.0
                entry.failure = exc
                entry.failure_until = self._clock() + self._failure_cooldown_seconds
            raise
        finally:
            flight = entry.flight
            current_task = asyncio.current_task()
            if flight is not None and flight.task is current_task:
                entry.flight = None


__all__ = [
    "PROVIDER_MODEL_LIST_FAILURE_COOLDOWN_SECONDS",
    "PROVIDER_MODEL_LIST_TTL_SECONDS",
    "ProviderModelListCache",
]
