"""Tests for the backend model lease keep-alive scheduler job."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.identifiers import ProviderId, ProviderModelId
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobStatus
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseProviderFailure, ModelLeaseProviderFailureState
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.usecase.chat.load_model import LoadModelUseCase
from filomesa.usecase.maintenance.model_lease_keep_alive import ModelLeaseKeepAliveJob
from tests.fakes.provider_streaming import ProviderStreamingNotImplemented


def _context() -> MaintenanceJobContext:
    return MaintenanceJobContext(started_at=datetime(2026, 6, 26, tzinfo=UTC), maintenance_run_token="test-run")


class _Lock:
    def __init__(self, events: list[str], model_id: str) -> None:
        self._events = events
        self._model_id = model_id

    async def __aenter__(self) -> _Lock:
        self._events.append(f"lock-enter:{self._model_id}")
        return self

    async def __aexit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self._events.append(f"lock-exit:{self._model_id}")


class _Coordination:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    def lock(self, model_identifier: ModelIdentifier) -> _Lock:
        return _Lock(self._events, model_identifier.to_wire_value())


class _SchedulerQuery:
    def __init__(self, events: list[str], model_identifiers: list[ModelIdentifier], active_models: set[str]) -> None:
        self._events = events
        self._model_identifiers = model_identifiers
        self._active_models = active_models

    async def list_active_model_identifiers(self) -> list[ModelIdentifier]:
        self._events.append("list-active-models")
        return self._model_identifiers

    async def has_active_lease(self, model_identifier: ModelIdentifier) -> bool:
        wire = model_identifier.to_wire_value()
        self._events.append(f"has-active-lease:{wire}")
        return wire in self._active_models


class _BlockingSchedulerQuery(_SchedulerQuery):
    def __init__(self, events: list[str]) -> None:
        super().__init__(events, [], set())
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def list_active_model_identifiers(self) -> list[ModelIdentifier]:
        self.started.set()
        await self.release.wait()
        return await super().list_active_model_identifiers()


class _ProviderFailureRepository:
    def __init__(self, events: list[str]) -> None:
        self._events = events
        self.states: dict[str, ModelLeaseProviderFailureState] = {}

    async def set_failure(
        self, *, model_identifier: ModelIdentifier, state: ModelLeaseProviderFailureState
    ) -> ModelLeaseProviderFailure:
        wire = model_identifier.to_wire_value()
        self._events.append(f"set-failure:{wire}:{state}")
        self.states[wire] = state
        return ModelLeaseProviderFailure(model_identifier=model_identifier, state=state, updated_at=datetime.now(UTC))

    async def clear_failure(self, model_identifier: ModelIdentifier) -> None:
        wire = model_identifier.to_wire_value()
        self._events.append(f"clear-failure:{wire}")
        self.states.pop(wire, None)

    async def clear_keep_alive_failure(self, model_identifier: ModelIdentifier) -> None:
        wire = model_identifier.to_wire_value()
        self._events.append(f"clear-keep-alive-failure:{wire}")
        if self.states.get(wire) is ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED:
            del self.states[wire]

    async def list_failures(self) -> list[ModelLeaseProviderFailure]:
        return [
            ModelLeaseProviderFailure(
                model_identifier=ModelIdentifier.parse(wire), state=state, updated_at=datetime.now(UTC)
            )
            for wire, state in self.states.items()
        ]


class _Uow:
    def __init__(self, scheduler_query: _SchedulerQuery, coordination: _Coordination, events: list[str]) -> None:
        self.model_lease_scheduler_query = scheduler_query
        self.model_lease_coordination = coordination
        self.model_lease_provider_failure = _ProviderFailureRepository(events)
        self._events = events
        self._entered = False

    async def __aenter__(self) -> _Uow:
        if self._entered:
            raise RuntimeError("UnitOfWork already entered")
        self._entered = True
        self._events.append("uow-enter")
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object
    ) -> None:
        self._entered = False
        self._events.append("uow-exit")

    async def commit(self) -> None:
        self._events.append("commit")


class _Provider(ProviderStreamingNotImplemented):
    def __init__(self, events: list[str], *, fail: bool = False, management_supported: bool = True) -> None:
        self._events = events
        self._fail = fail
        self._management_supported = management_supported

    @property
    def supports_model_management(self) -> bool:
        return self._management_supported

    async def get_available_models(self) -> list[Model]:
        raise NotImplementedError

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise NotImplementedError

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        raise NotImplementedError

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        self._events.append(f"load:{provider_model_id}")
        if self._fail:
            raise AppException(ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED, "boom")

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        raise NotImplementedError


class _ProviderRegistry:
    """ProviderRegistryInterface double exercising only resolve_async() for scheduler tests."""

    def __init__(self, providers: dict[str, _Provider]) -> None:
        self._providers = providers

    def get(self, provider_id: ProviderId) -> _Provider:
        return self._providers[provider_id]

    def get_any(self, provider_id: ProviderId) -> _Provider:
        raise NotImplementedError

    def list_provider_ids(self) -> list[ProviderId]:
        raise NotImplementedError

    async def resolve_async(self, model_identifier: ModelIdentifier) -> _Provider:
        return self._providers[model_identifier.provider_id]

    async def resolve_identifier_async(self, model_identifier: ModelIdentifier) -> ModelIdentifier:
        return model_identifier

    def get_provider_name(self, provider_id: ProviderId) -> str | None:
        raise NotImplementedError

    def get_provider_type(self, provider_id: ProviderId) -> ProviderType | None:
        raise NotImplementedError

    def register(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        *,
        name: str | None = None,
        provider_type: ProviderType | None = None,
        is_active: bool = True,
    ) -> None:
        raise NotImplementedError

    def unregister(self, provider_id: ProviderId) -> None:
        raise NotImplementedError

    def set_active(self, provider_id: ProviderId, is_active: bool) -> None:
        raise NotImplementedError

    def update(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        *,
        name: str | None = None,
        provider_type: ProviderType | None = None,
        is_active: bool = True,
    ) -> None:
        raise NotImplementedError


def _job(
    events: list[str],
    *,
    model_identifiers: list[ModelIdentifier],
    active_models: set[str],
    providers: dict[str, _Provider],
) -> tuple[ModelLeaseKeepAliveJob, _Uow]:
    uow = _Uow(_SchedulerQuery(events, model_identifiers, active_models), _Coordination(events), events)
    load_usecase = LoadModelUseCase(_ProviderRegistry(providers))
    return ModelLeaseKeepAliveJob(uow_factory=lambda: uow, load_model_usecase=load_usecase), uow


@pytest.mark.asyncio
async def test_keep_alive_reaggregates_and_loads_each_active_model() -> None:
    events: list[str] = []
    model = ModelIdentifier.parse("provider/model")
    job, _uow = _job(
        events,
        model_identifiers=[model],
        active_models={"provider/model"},
        providers={"provider": _Provider(events)},
    )

    result = await job.run(_context())

    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 1
    assert result.error_count == 0
    assert events == [
        "uow-enter",
        "list-active-models",
        "uow-exit",
        "uow-enter",
        "lock-enter:provider/model",
        "has-active-lease:provider/model",
        "load:model",
        "clear-failure:provider/model",
        "commit",
        "lock-exit:provider/model",
        "uow-exit",
    ]


@pytest.mark.asyncio
async def test_keep_alive_skips_model_that_expired_between_list_and_lock() -> None:
    """The scheduler must re-check the active lease under the coordination lock (TOCTOU-safe)."""
    events: list[str] = []
    model = ModelIdentifier.parse("provider/model")
    job, _uow = _job(
        events,
        model_identifiers=[model],
        active_models=set(),
        providers={"provider": _Provider(events)},
    )

    result = await job.run(_context())

    assert result.processed_count == 0
    assert result.error_count == 0
    assert "load:model" not in events
    assert events == [
        "uow-enter",
        "list-active-models",
        "uow-exit",
        "uow-enter",
        "lock-enter:provider/model",
        "has-active-lease:provider/model",
        "lock-exit:provider/model",
        "uow-exit",
    ]


@pytest.mark.asyncio
async def test_keep_alive_aggregates_across_multiple_models_independently() -> None:
    events: list[str] = []
    model_a = ModelIdentifier.parse("provider-a/model")
    model_b = ModelIdentifier.parse("provider-b/model")
    job, _uow = _job(
        events,
        model_identifiers=[model_a, model_b],
        active_models={"provider-a/model", "provider-b/model"},
        providers={"provider-a": _Provider(events), "provider-b": _Provider(events)},
    )

    result = await job.run(_context())

    assert result.processed_count == 2
    assert result.error_count == 0
    assert events.count("load:model") == 2


@pytest.mark.asyncio
async def test_keep_alive_counts_provider_failure_without_blocking_other_models() -> None:
    events: list[str] = []
    failing_model = ModelIdentifier.parse("failing/model")
    healthy_model = ModelIdentifier.parse("healthy/model")
    job, uow = _job(
        events,
        model_identifiers=[failing_model, healthy_model],
        active_models={"failing/model", "healthy/model"},
        providers={
            "failing": _Provider(events, fail=True),
            "healthy": _Provider(events),
        },
    )

    result = await job.run(_context())

    assert result.processed_count == 1
    assert result.error_count == 1
    assert uow.model_lease_provider_failure.states["failing/model"] == ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
    assert "healthy/model" not in uow.model_lease_provider_failure.states


@pytest.mark.asyncio
async def test_keep_alive_is_a_noop_when_no_leases_are_active() -> None:
    events: list[str] = []
    job, _uow = _job(events, model_identifiers=[], active_models=set(), providers={})

    result = await job.run(_context())

    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 0
    assert result.error_count == 0
    assert events == ["uow-enter", "list-active-models", "uow-exit"]


@pytest.mark.asyncio
async def test_keep_alive_is_idempotent_and_duplicate_safe_across_repeated_ticks() -> None:
    """At-least-once scheduler cadence must be safe to run repeatedly for the same model."""
    events: list[str] = []
    model = ModelIdentifier.parse("provider/model")
    job, _uow = _job(
        events,
        model_identifiers=[model],
        active_models={"provider/model"},
        providers={"provider": _Provider(events)},
    )

    first = await job.run(_context())
    second = await job.run(_context())

    assert first.processed_count == 1
    assert second.processed_count == 1
    assert events.count("load:model") == 2


@pytest.mark.asyncio
async def test_keep_alive_parallel_invocations_get_distinct_uow_instances() -> None:
    events: list[str] = []
    uows = [
        _Uow(_SchedulerQuery(events, [], set()), _Coordination(events), events),
        _Uow(_SchedulerQuery(events, [], set()), _Coordination(events), events),
    ]
    job = ModelLeaseKeepAliveJob(
        uow_factory=lambda: uows.pop(),
        load_model_usecase=LoadModelUseCase(_ProviderRegistry({})),
    )

    results = await asyncio.gather(job.run(_context()), job.run(_context()))

    assert [result.processed_count for result in results] == [0, 0]
    assert events.count("uow-enter") == 2
    assert events.count("uow-exit") == 2


@pytest.mark.asyncio
async def test_keep_alive_cancellation_exits_the_invocation_uow() -> None:
    events: list[str] = []
    query = _BlockingSchedulerQuery(events)
    uow = _Uow(query, _Coordination(events), events)
    job = ModelLeaseKeepAliveJob(
        uow_factory=lambda: uow,
        load_model_usecase=LoadModelUseCase(_ProviderRegistry({})),
    )
    task = asyncio.create_task(job.run(_context()))

    await query.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert events == ["uow-enter", "uow-exit"]


@pytest.mark.asyncio
async def test_keep_alive_cleans_orphaned_keep_alive_failure_without_counting_it() -> None:
    events: list[str] = []
    model = ModelIdentifier.parse("provider/orphan")
    job, uow = _job(events, model_identifiers=[], active_models=set(), providers={})
    uow.model_lease_provider_failure.states["provider/orphan"] = ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED

    result = await job.run(_context())

    assert (result.processed_count, result.error_count) == (0, 0)
    assert model.to_wire_value() not in uow.model_lease_provider_failure.states
    assert events == [
        "uow-enter",
        "list-active-models",
        "uow-exit",
        "uow-enter",
        "lock-enter:provider/orphan",
        "has-active-lease:provider/orphan",
        "clear-keep-alive-failure:provider/orphan",
        "commit",
        "lock-exit:provider/orphan",
        "uow-exit",
    ]


@pytest.mark.asyncio
async def test_keep_alive_keeps_failure_rows_that_are_not_orphaned_keep_alive_failures() -> None:
    events: list[str] = []
    job, uow = _job(
        events,
        model_identifiers=[],
        active_models={"provider/leased"},
        providers={},
    )
    states = uow.model_lease_provider_failure.states
    states["provider/leased"] = ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
    states["provider/unload"] = ModelLeaseProviderFailureState.UNLOAD_FAILED
    states["provider/load"] = ModelLeaseProviderFailureState.LOAD_FAILED

    await job.run(_context())

    assert states == {
        "provider/leased": ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED,
        "provider/unload": ModelLeaseProviderFailureState.UNLOAD_FAILED,
        "provider/load": ModelLeaseProviderFailureState.LOAD_FAILED,
    }
    assert not any(event.startswith("clear-keep-alive-failure") for event in events)
