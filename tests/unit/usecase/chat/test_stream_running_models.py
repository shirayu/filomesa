"""Tests for StreamRunningModelsUseCase."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import pytest

from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.chat.stream_running_models import (
    StreamRunningModelsUseCase,
    StreamRunningModelsUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""

type _Update = list[str] | ModelStatusSnapshot


def _snap(ready: list[str], *, refresh: bool = False) -> ModelStatusSnapshot:
    return ModelStatusSnapshot(ready_model_ids=ready, catalog_refresh_required=refresh)


def _as_snapshot(update: _Update) -> ModelStatusSnapshot:
    return update if isinstance(update, ModelStatusSnapshot) else _snap(update)


class _NoopProvider:
    """No-op provider: stream_model_status returns immediately without yielding."""

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            if _NEVER_YIELDS:
                yield ModelStatusSnapshot()

        return _gen()

    async def get_available_models(self) -> list[Any]:  # pragma: no cover
        return []

    async def complete_chat(self, request: Any) -> Any:  # pragma: no cover
        raise NotImplementedError

    def stream_chat_from_messages(
        self, messages: Any, model: Any, params: Any
    ) -> AsyncGenerator[ChatStreamEvent]:  # pragma: no cover
        async def _gen() -> AsyncGenerator[ChatStreamEvent]:
            if _NEVER_YIELDS:
                yield event_from_sse_fixture("")
            raise NotImplementedError

        return _gen()

    async def load_model(self, model_id: str) -> None:  # pragma: no cover
        pass

    async def unload_model(self, model_id: str) -> None:  # pragma: no cover
        pass


class _UnsupportedManagementProvider(_NoopProvider):
    @property
    def supports_model_management(self) -> bool:
        return False


class _FixedProvider(_NoopProvider):
    """Provider that yields a fixed sequence of model lists, then stops."""

    def __init__(self, sequences: list[_Update]) -> None:
        self._sequences = sequences

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        sequences = self._sequences

        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            for snapshot in sequences:
                yield _as_snapshot(snapshot)

        return _gen()


class _ManagementProvider(_FixedProvider):
    @property
    def supports_model_management(self) -> bool:
        return True


class _BarrierBurstProvider(_FixedProvider):
    """Provider that emits its entire fixed burst after an explicit release."""

    def __init__(self, snapshots: list[_Update]) -> None:
        self._snapshots = snapshots
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            self.started.set()
            await self.release.wait()
            for snapshot in self._snapshots:
                yield _as_snapshot(snapshot)

        return _gen()


class _LifecycleProvider(_NoopProvider):
    """Provider that yields once and records closure of its subscription."""

    def __init__(self, model_id: str) -> None:
        self.model_id = model_id
        self.started = asyncio.Event()
        self.closed = asyncio.Event()

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            try:
                self.started.set()
                yield _snap([self.model_id])
                await asyncio.Event().wait()
            finally:
                self.closed.set()

        return _gen()


class _FailingProvider(_NoopProvider):
    """Provider that fails after announcing that its subscription started."""

    @property
    def supports_model_management(self) -> bool:
        return True

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            self.started.set()
            await self.release.wait()
            if _NEVER_YIELDS:
                yield ModelStatusSnapshot()
            raise RuntimeError("provider stream failed")

        return _gen()


def _registry(*providers: tuple[str, object]) -> ProviderRegistry:
    registry = make_provider_registry()
    for pid, provider in providers:
        registry.register(pid, provider)  # pyright: ignore[reportArgumentType]  # test stubs satisfy LLMProviderInterface at runtime
    return registry


@pytest.mark.asyncio
async def test_no_providers_yields_nothing() -> None:
    registry = make_provider_registry()
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    assert results == []


@pytest.mark.asyncio
async def test_capability_is_absent_without_providers() -> None:
    usecase = _usecase(make_provider_registry())
    assert usecase.supports_model_status_stream() is False


@pytest.mark.asyncio
async def test_capability_is_absent_for_unsupported_providers() -> None:
    usecase = _usecase(_registry(("p1", _UnsupportedManagementProvider())))
    assert usecase.supports_model_status_stream() is False


@pytest.mark.asyncio
async def test_capability_is_present_when_supported_provider_has_no_ready_models() -> None:
    usecase = _usecase(_registry(("p1", _ManagementProvider([]))))
    assert usecase.supports_model_status_stream() is True
    assert [item async for item in usecase.execute(StreamRunningModelsUseCaseRequest())] == []


@pytest.mark.asyncio
async def test_noop_only_provider_yields_nothing() -> None:
    registry = _registry(("p1", _NoopProvider()))
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    assert results == []


@pytest.mark.asyncio
async def test_single_provider_qualifies_model_ids() -> None:
    registry = _registry(("llama", _FixedProvider([["model-a", "owner/model-b"]])))
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    assert len(results) == 1
    assert sorted(results[0].running_models) == ["llama/model-a", "llama/owner/model-b"]


@pytest.mark.asyncio
async def test_multi_update_single_provider() -> None:
    registry = _registry(("p", _FixedProvider([["m1"], ["m1", "m2"]])))
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    assert results[-1].running_models == ["p/m1", "p/m2"]


@pytest.mark.asyncio
async def test_noop_provider_does_not_block_active_provider() -> None:
    """A no-op provider completes immediately; stream should still yield from active provider."""
    registry = _registry(
        ("noop", _NoopProvider()),
        ("active", _FixedProvider([["x"]])),
    )
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    assert any("active/x" in r.running_models for r in results)


@pytest.mark.asyncio
async def test_two_active_providers_aggregate_snapshots() -> None:
    registry = _registry(
        ("p1", _FixedProvider([["m1"]])),
        ("p2", _FixedProvider([["m2"]])),
    )
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    final = results[-1].running_models
    assert "p1/m1" in final
    assert "p2/m2" in final


@pytest.mark.asyncio
async def test_aggregated_list_is_sorted() -> None:
    registry = _registry(
        ("z-prov", _FixedProvider([["z-model", "a-model"]])),
    )
    usecase = _usecase(registry)
    results = [r async for r in usecase.execute(StreamRunningModelsUseCaseRequest())]
    assert results[-1].running_models == sorted(results[-1].running_models)


@pytest.mark.asyncio
async def test_latest_snapshot_per_provider_is_retained_while_other_provider_is_pending() -> None:
    first = _BarrierBurstProvider([["stale-a"], ["stale-b"], ["latest-a"]])
    second = _BarrierBurstProvider([["latest-z"]])
    usecase = _usecase(_registry(("a", first), ("z", second)))
    stream = usecase.execute(StreamRunningModelsUseCaseRequest())

    first_result = asyncio.create_task(anext(stream))
    await asyncio.gather(first.started.wait(), second.started.wait())
    first.release.set()

    result = await asyncio.wait_for(first_result, timeout=1)
    assert result.running_models == ["a/latest-a"]

    end_result = asyncio.create_task(anext(stream))
    await asyncio.sleep(0)
    assert not end_result.done()
    second.release.set()

    final_result = await asyncio.wait_for(end_result, timeout=1)
    assert final_result.running_models == ["a/latest-a", "z/latest-z"]
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


@pytest.mark.asyncio
async def test_downstream_disconnect_closes_provider_subscriptions() -> None:
    first = _LifecycleProvider("first")
    second = _LifecycleProvider("second")
    stream = _usecase(_registry(("p1", first), ("p2", second))).execute(StreamRunningModelsUseCaseRequest())

    await anext(stream)
    await asyncio.gather(first.started.wait(), second.started.wait())
    await stream.aclose()

    await asyncio.wait_for(asyncio.gather(first.closed.wait(), second.closed.wait()), timeout=1)
    assert first.closed.is_set() and second.closed.is_set()


@pytest.mark.asyncio
async def test_provider_failure_closes_remaining_subscriptions() -> None:
    failing = _FailingProvider()
    active = _LifecycleProvider("active")
    usecase = _usecase(_registry(("failure", failing), ("active", active)))
    assert usecase.supports_model_status_stream() is True
    stream = usecase.execute(StreamRunningModelsUseCaseRequest())

    first_result = await asyncio.wait_for(anext(stream), timeout=1)
    assert first_result.running_models == ["active/active"]
    await failing.started.wait()
    failing.release.set()

    with pytest.raises(ExceptionGroup) as error:
        await anext(stream)
    assert error.value.subgroup(lambda item: isinstance(item, RuntimeError) and str(item) == "provider stream failed")

    await asyncio.wait_for(active.closed.wait(), timeout=1)


class _RecordingCache:
    """Cache double recording invalidations with the frames published so far."""

    def __init__(self) -> None:
        self.invalidated: list[str] = []

    def invalidate(self, provider_id: str) -> None:
        self.invalidated.append(provider_id)


def _usecase(registry: ProviderRegistry, cache: _RecordingCache | None = None) -> StreamRunningModelsUseCase:
    return StreamRunningModelsUseCase(registry, cache or _RecordingCache())  # pyright: ignore[reportArgumentType]  # recording double implements invalidate


async def _drain(usecase: StreamRunningModelsUseCase) -> list[tuple[list[str], bool]]:
    return [
        (r.running_models, r.catalog_refresh_required)
        async for r in usecase.execute(StreamRunningModelsUseCaseRequest())
    ]


@pytest.mark.asyncio
async def test_initial_true_then_false_burst_yields_latest_ready_ids_with_true() -> None:
    provider = _BarrierBurstProvider([_snap(["a"], refresh=True), _snap(["a", "b"]), _snap(["b"])])
    provider.release.set()
    frames = await _drain(_usecase(_registry(("p", provider))))
    assert frames == [(["p/b"], True)]


@pytest.mark.asyncio
async def test_change_true_then_false_burst_yields_true_then_runtime_only_false() -> None:
    provider = _BarrierBurstProvider([_snap(["a"], refresh=True)])
    stream = _usecase(_registry(("p", provider))).execute(StreamRunningModelsUseCaseRequest())
    task = asyncio.create_task(anext(stream))
    await provider.started.wait()
    provider.release.set()
    first = await asyncio.wait_for(task, timeout=1)
    assert (first.running_models, first.catalog_refresh_required) == (["p/a"], True)
    await stream.aclose()

    burst = _BarrierBurstProvider([_snap(["a"], refresh=True), _snap([]), _snap(["c"])])
    burst.release.set()
    assert await _drain(_usecase(_registry(("p", burst)))) == [(["p/c"], True)]

    sequential = _SequentialProvider([[_snap(["a"], refresh=True)], [_snap(["a", "b"])]])
    frames = await _drain(_usecase(_registry(("p", sequential))))
    assert frames == [(["p/a"], True), (["p/a", "p/b"], False)]


class _SequentialProvider(_NoopProvider):
    """Provider that yields one batch per downstream-driven step, awaiting a release between batches."""

    def __init__(self, batches: list[list[ModelStatusSnapshot]]) -> None:
        self._batches = batches

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        batches = self._batches

        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            for batch in batches:
                for snapshot in batch:
                    yield snapshot
                await asyncio.sleep(0)
                await asyncio.sleep(0)

        return _gen()


@pytest.mark.asyncio
async def test_failure_update_cannot_erase_pending_true() -> None:
    provider = _BarrierBurstProvider([_snap(["a"], refresh=True), ModelStatusSnapshot()])
    provider.release.set()
    frames = await _drain(_usecase(_registry(("p", provider))))
    assert frames == [([], True)]


@pytest.mark.asyncio
async def test_two_provider_interleaving_ors_obligations_across_providers() -> None:
    first = _BarrierBurstProvider([_snap(["a"], refresh=True)])
    second = _BarrierBurstProvider([_snap(["z"], refresh=False)])
    usecase = _usecase(_registry(("a", first), ("z", second)))
    stream = usecase.execute(StreamRunningModelsUseCaseRequest())

    task = asyncio.create_task(anext(stream))
    await asyncio.gather(first.started.wait(), second.started.wait())
    second.release.set()
    first.release.set()
    frame = await asyncio.wait_for(task, timeout=1)
    assert frame.running_models == ["a/a", "z/z"]
    assert frame.catalog_refresh_required is True
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


@pytest.mark.asyncio
async def test_obligation_arriving_while_consumer_paused_is_kept_for_next_frame() -> None:
    gate = asyncio.Event()
    resume = asyncio.Event()

    class _Gated(_NoopProvider):
        def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
            async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
                yield _snap(["a"], refresh=True)
                gate.set()
                await resume.wait()
                yield _snap(["a", "b"], refresh=True)
                yield _snap(["b"])

            return _gen()

    stream = _usecase(_registry(("p", _Gated()))).execute(StreamRunningModelsUseCaseRequest())
    first = await asyncio.wait_for(anext(stream), timeout=1)
    assert first.catalog_refresh_required is True
    await gate.wait()
    resume.set()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    second = await asyncio.wait_for(anext(stream), timeout=1)
    assert (second.running_models, second.catalog_refresh_required) == (["p/b"], True)
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


@pytest.mark.asyncio
async def test_same_ready_ids_do_not_suppress_refresh_frame() -> None:
    provider = _SequentialProvider([[_snap(["a"])], [_snap(["a"], refresh=True)], [_snap(["a"])]])
    frames = await _drain(_usecase(_registry(("p", provider))))
    assert frames == [(["p/a"], False), (["p/a"], True), (["p/a"], False)]


@pytest.mark.asyncio
async def test_refresh_invalidates_only_that_provider_cache_before_publication() -> None:
    cache = _RecordingCache()
    observed_at_publication: list[list[str]] = []
    provider = _SequentialProvider([[_snap(["a"], refresh=True)], [_snap(["a"])]])
    other = _SequentialProvider([[_snap(["x"])]])
    usecase = _usecase(_registry(("p", provider), ("q", other)), cache)
    async for response in usecase.execute(StreamRunningModelsUseCaseRequest()):
        if response.catalog_refresh_required:
            observed_at_publication.append(list(cache.invalidated))
    assert cache.invalidated == ["p"]
    assert observed_at_publication == [["p"]]


@pytest.mark.asyncio
async def test_fatal_failure_then_fresh_connection_recovers_with_initial_true() -> None:
    failing = _FailingProvider()
    stream = _usecase(_registry(("f", failing))).execute(StreamRunningModelsUseCaseRequest())
    task = asyncio.create_task(anext(stream))
    await failing.started.wait()
    failing.release.set()
    with pytest.raises(ExceptionGroup):
        await task

    fresh = _ManagementProvider([_snap(["a"], refresh=True)])
    frames = await _drain(_usecase(_registry(("f", fresh))))
    assert frames == [(["f/a"], True)]
