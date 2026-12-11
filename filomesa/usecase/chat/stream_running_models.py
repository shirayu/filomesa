"""Use case for streaming running model status from configured providers."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator, Callable

from pydantic import Field

from filomesa.domain.services.llm_provider import supports_model_management
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import DurationMilliseconds, ProviderId, WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class StreamRunningModelsUseCaseRequest(UseCaseRequest):
    """Request for streaming running models."""

    pass


class RunningModelLoading(UseCaseResponse):
    """One starting model with optional upstream telemetry."""

    model_id: WireModelId
    progress_fraction: float | None = None
    message: str | None = None
    loading_elapsed_ms: DurationMilliseconds | None = None
    """Milliseconds this stream has observed the model starting, as of the frame; not upstream load time."""


class StreamRunningModelsUseCaseResponse(UseCaseResponse):
    """One aggregated snapshot of ready and starting model IDs across all providers."""

    running_models: list[WireModelId]
    loading_models: list[RunningModelLoading] = Field(default_factory=list[RunningModelLoading])
    paused_models: list[WireModelId] = Field(default_factory=list[WireModelId])
    """Local models whose upstream currently rejects inference because it is paused."""
    catalog_refresh_required: bool


class _StreamState:
    """Retained and pending per-provider state, plus refresh obligations since the last frame.

    Pending updates coalesce by provider. A None loading replacement never erases
    an earlier unpublished replacement; a later accepted one supersedes it.
    """

    def __init__(self, provider_ids: list[ProviderId], monotonic: Callable[[], float]) -> None:
        self._monotonic = monotonic
        # Monotonic time each (provider, model) loading was first observed; lives only for this subscription.
        self._loading_started: dict[tuple[ProviderId, WireModelId], float] = {}
        self.ready: dict[ProviderId, list[WireModelId]] = {pid: [] for pid in provider_ids}
        self.loading: dict[ProviderId, list[RunningModelLoading]] = {pid: [] for pid in provider_ids}
        self.paused: dict[ProviderId, list[WireModelId]] = {pid: [] for pid in provider_ids}
        self.pending_paused: dict[ProviderId, list[WireModelId]] = {}
        self.pending_ready: dict[ProviderId, list[WireModelId]] = {}
        self.pending_loading: dict[ProviderId, list[RunningModelLoading]] = {}
        self.refresh_pending = False

    def has_pending(self) -> bool:
        return bool(self.pending_ready or self.pending_loading or self.pending_paused)

    def effective_loading(self, provider_id: ProviderId) -> list[RunningModelLoading]:
        return self.pending_loading.get(provider_id, self.loading[provider_id])

    def track_loading(self, provider_id: ProviderId, model_ids: list[WireModelId]) -> None:
        """Keep the first-observed time of still-loading models and drop the rest for this provider."""
        now = self._monotonic()
        previous = {key: started for key, started in self._loading_started.items() if key[0] == provider_id}
        for key in previous:
            del self._loading_started[key]
        for model_id in model_ids:
            key = (provider_id, model_id)
            self._loading_started[key] = previous.get(key, now)

    def _elapsed_ms(self, provider_id: ProviderId, entry: RunningModelLoading, now: float) -> RunningModelLoading:
        # Every retained loading entry was registered by track_loading() when it was staged.
        started = self._loading_started[(provider_id, entry.model_id)]
        loading_elapsed_ms: DurationMilliseconds = max(0, int((now - started) * 1000))
        return entry.model_copy(update={"loading_elapsed_ms": loading_elapsed_ms})

    def commit(self) -> StreamRunningModelsUseCaseResponse:
        """Apply pending updates and build a frame, clearing pending state and obligations."""
        self.ready.update(self.pending_ready)
        self.loading.update(self.pending_loading)
        self.paused.update(self.pending_paused)
        self.pending_paused.clear()
        self.pending_ready.clear()
        self.pending_loading.clear()
        # Capture and clear before yielding so obligations that arrive while
        # the consumer is paused belong to the next frame.
        refresh_required = self.refresh_pending
        self.refresh_pending = False
        now = self._monotonic()
        return StreamRunningModelsUseCaseResponse(
            running_models=sorted({model for models in self.ready.values() for model in models}),
            loading_models=sorted(
                (
                    self._elapsed_ms(provider_id, entry, now)
                    for provider_id, entries in self.loading.items()
                    for entry in entries
                ),
                key=lambda entry: entry.model_id,
            ),
            paused_models=sorted({model for models in self.paused.values() for model in models}),
            catalog_refresh_required=refresh_required,
        )


async def _consume_latest_snapshots(
    provider_ids: list[ProviderId],
    state: _StreamState,
    completed_providers: set[ProviderId],
    snapshots_changed: asyncio.Event,
) -> AsyncGenerator[StreamRunningModelsUseCaseResponse]:
    while True:
        await snapshots_changed.wait()
        snapshots_changed.clear()

        if state.has_pending():
            yield state.commit()

        if len(completed_providers) == len(provider_ids) and not state.has_pending():
            break


class StreamRunningModelsUseCase:
    """Streams ready and starting model state and catalog refresh obligations as upstream state changes.

    Subscribes to every provider's stream_model_status() in parallel via
    asyncio.TaskGroup. Pending updates coalesce by provider so slow consumers
    receive the latest available snapshot from each provider; loading state is
    retained per provider across transport failures and cleared when that
    provider's stream ends. Each loading entry carries the monotonic time elapsed
    since this stream first observed it starting; that origin survives progress
    updates and transport failures and is dropped when the model leaves loading
    or its provider's stream ends. The stream ends
    after every subscription task completes and all pending snapshots have been
    yielded (no-op providers complete immediately; llama-swap providers run
    until the client disconnects or is cancelled).

    Refresh obligations are OR-ed across updates since the previous frame and
    across providers. The provider's discovery cache entry is invalidated before
    its obligation can be published.
    """

    def __init__(
        self,
        provider_registry: ProviderRegistryInterface,
        provider_model_list_cache: ProviderModelListCacheInterface,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._monotonic = monotonic
        self._provider_registry = provider_registry
        self._provider_model_list_cache = provider_model_list_cache

    def supports_model_status_stream(self) -> bool:
        """Return whether any active provider can deliver model status updates."""
        return any(
            supports_model_management(self._provider_registry.get(provider_id))
            for provider_id in self._provider_registry.list_provider_ids()
        )

    def _accept_status(
        self,
        provider_id: ProviderId,
        status: ModelStatusSnapshot,
        state: _StreamState,
    ) -> None:
        """Record a refresh obligation (invalidating first) and stage the qualified update."""
        if status.catalog_refresh_required:
            self._provider_model_list_cache.invalidate(provider_id)
            state.refresh_pending = True
        state.pending_ready[provider_id] = [
            ModelIdentifier.from_provider_model_id(provider_id, provider_model_id).to_wire_value()
            for provider_model_id in status.ready_model_ids
        ]
        # Pause is replaced by every snapshot, so a transport failure (empty) never keeps a stale pause.
        state.pending_paused[provider_id] = [
            ModelIdentifier.from_provider_model_id(provider_id, provider_model_id).to_wire_value()
            for provider_model_id in status.paused_model_ids
        ]
        if status.loading_models is not None:
            loading = [
                RunningModelLoading(
                    model_id=ModelIdentifier.from_provider_model_id(
                        provider_id, entry.provider_model_id
                    ).to_wire_value(),
                    progress_fraction=entry.progress_fraction,
                    message=entry.message,
                )
                for entry in status.loading_models
            ]
            state.track_loading(provider_id, [entry.model_id for entry in loading])
            state.pending_loading[provider_id] = loading

    def execute(self, request: StreamRunningModelsUseCaseRequest) -> AsyncGenerator[StreamRunningModelsUseCaseResponse]:
        return self._stream(request)

    async def _stream(
        self, request: StreamRunningModelsUseCaseRequest
    ) -> AsyncGenerator[StreamRunningModelsUseCaseResponse]:
        provider_ids: list[ProviderId] = self._provider_registry.list_provider_ids()
        if not provider_ids:
            return

        state = _StreamState(provider_ids, self._monotonic)
        completed_providers: set[ProviderId] = set()
        snapshots_changed = asyncio.Event()

        async def _subscribe(provider_id: ProviderId) -> None:
            provider = self._provider_registry.get(provider_id)
            try:
                async for status in provider.stream_model_status():
                    self._accept_status(provider_id, status, state)
                    snapshots_changed.set()
                # The generator ended: its startup state can no longer be updated or trusted.
                state.track_loading(provider_id, [])
                if state.pending_paused.get(provider_id, state.paused[provider_id]):
                    state.pending_paused[provider_id] = []
                if state.effective_loading(provider_id):
                    state.pending_loading[provider_id] = []
            finally:
                completed_providers.add(provider_id)
                snapshots_changed.set()

        async with asyncio.TaskGroup() as tg:
            subscription_tasks: list[asyncio.Task[None]] = []
            for pid in provider_ids:
                subscription_tasks.append(tg.create_task(_subscribe(pid)))

            try:
                async for response in _consume_latest_snapshots(
                    provider_ids,
                    state,
                    completed_providers,
                    snapshots_changed,
                ):
                    yield response
            except GeneratorExit:
                for task in subscription_tasks:
                    task.cancel()
