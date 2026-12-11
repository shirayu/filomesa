"""StreamRunningModelsUseCase startup (loading) state tests with handwritten literal expectations."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import pytest

from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelLoadingStatus, ModelStatusSnapshot
from filomesa.usecase.chat.stream_running_models import (
    StreamRunningModelsUseCase,
    StreamRunningModelsUseCaseRequest,
    StreamRunningModelsUseCaseResponse,
)
from tests.factories.provider_registry import make_provider_registry

type _Frame = tuple[list[str], list[tuple[str, float | None, str | None]], bool]


class _Invalidations:
    def invalidate(self, provider_id: str) -> None:
        pass


class _ScriptedProvider:
    """Provider yielding a fixed burst without yielding control; optionally stays connected afterwards."""

    def __init__(self, snapshots: list[ModelStatusSnapshot], *, hold: bool = True) -> None:
        self._snapshots = snapshots
        self._hold = hold

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            for snapshot in self._snapshots:
                yield snapshot
            if self._hold:
                await asyncio.Event().wait()

        return _gen()

    async def get_available_models(self) -> list[Any]:  # pragma: no cover
        return []

    async def complete_chat(self, request: Any) -> Any:  # pragma: no cover
        raise NotImplementedError

    def stream_chat_from_messages(
        self, messages: Any, model: Any, params: Any
    ) -> AsyncGenerator[ChatStreamEvent]:  # pragma: no cover
        raise NotImplementedError

    async def load_model(self, model_id: str) -> None:  # pragma: no cover
        pass

    async def unload_model(self, model_id: str) -> None:  # pragma: no cover
        pass


class _SteppedProvider(_ScriptedProvider):
    """Provider yielding one snapshot per event-loop turn so every update becomes its own frame."""

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            for snapshot in self._snapshots:
                yield snapshot
                await asyncio.sleep(0)
                await asyncio.sleep(0)

        return _gen()


def _usecase(*providers: tuple[str, object]) -> StreamRunningModelsUseCase:
    registry = make_provider_registry()
    for provider_id, provider in providers:
        registry.register(provider_id, provider)  # pyright: ignore[reportArgumentType]  # scripted stubs only implement streaming
    return StreamRunningModelsUseCase(registry, _Invalidations())  # pyright: ignore[reportArgumentType]  # no-op invalidation double


def _load(model_id: str, fraction: float | None = None, message: str | None = None) -> ModelLoadingStatus:
    return ModelLoadingStatus(provider_model_id=model_id, progress_fraction=fraction, message=message)


def _snap(
    loading: list[ModelLoadingStatus] | None, ready: list[str] | None = None, *, refresh: bool = False
) -> ModelStatusSnapshot:
    return ModelStatusSnapshot(ready_model_ids=ready or [], loading_models=loading, catalog_refresh_required=refresh)


def _as_frame(response: StreamRunningModelsUseCaseResponse) -> _Frame:
    return (
        response.running_models,
        [(e.model_id, e.progress_fraction, e.message) for e in response.loading_models],
        response.catalog_refresh_required,
    )


async def _all_frames(*providers: tuple[str, object]) -> list[_Frame]:
    return [_as_frame(r) async for r in _usecase(*providers).execute(StreamRunningModelsUseCaseRequest())]


async def _first_frame(*providers: tuple[str, object]) -> _Frame:
    """Return the first frame while every provider is still connected."""
    stream = _usecase(*providers).execute(StreamRunningModelsUseCaseRequest())
    try:
        return _as_frame(await asyncio.wait_for(anext(stream), timeout=1))
    finally:
        await stream.aclose()


@pytest.mark.asyncio
async def test_loading_entries_are_qualified_and_sorted() -> None:
    provider = _ScriptedProvider([_snap([_load("z", 0.5, "go"), _load("a")], ["r"])])
    assert await _first_frame(("p", provider)) == (["p/r"], [("p/a", None, None), ("p/z", 0.5, "go")], False)


@pytest.mark.asyncio
async def test_progress_only_update_publishes_with_unchanged_ready_ids() -> None:
    provider = _SteppedProvider([_snap([_load("s", 0.1)], ["r"], refresh=True), _snap([_load("s", 0.6)], ["r"])])
    frames = await _all_frames(("p", provider))
    assert frames[0] == (["p/r"], [("p/s", 0.1, None)], True)
    assert frames[1] == (["p/r"], [("p/s", 0.6, None)], False)


@pytest.mark.asyncio
async def test_ready_stopped_and_empty_snapshots_clear_loading() -> None:
    provider = _SteppedProvider([_snap([_load("s")]), _snap([], ["s"]), _snap([])])
    assert await _all_frames(("p", provider)) == [
        ([], [("p/s", None, None)], False),
        (["p/s"], [], False),
        ([], [], False),
    ]


@pytest.mark.asyncio
async def test_failure_retains_loading_but_clears_ready() -> None:
    provider = _SteppedProvider([_snap([_load("s", 0.2)], ["r"]), ModelStatusSnapshot()])
    frames = await _all_frames(("p", provider))
    assert frames[:2] == [(["p/r"], [("p/s", 0.2, None)], False), ([], [("p/s", 0.2, None)], False)]


@pytest.mark.asyncio
async def test_unpublished_loading_replacement_survives_later_failure() -> None:
    provider = _ScriptedProvider([_snap([_load("s", 0.4)], ["r"]), ModelStatusSnapshot()])
    assert await _first_frame(("p", provider)) == ([], [("p/s", 0.4, None)], False)


@pytest.mark.asyncio
async def test_latest_accepted_replacement_wins_over_earlier_one_and_failure() -> None:
    provider = _ScriptedProvider([_snap([_load("old")]), _snap([_load("new", 0.9)]), ModelStatusSnapshot()])
    assert await _first_frame(("p", provider)) == ([], [("p/new", 0.9, None)], False)


@pytest.mark.asyncio
async def test_failure_of_one_provider_keeps_other_provider_state() -> None:
    first = _ScriptedProvider([_snap([_load("a1")]), ModelStatusSnapshot()])
    second = _ScriptedProvider([_snap([_load("z1", 0.3)], ["zr"])])
    frame = await _first_frame(("a", first), ("z", second))
    assert frame == (["z/zr"], [("a/a1", None, None), ("z/z1", 0.3, None)], False)


@pytest.mark.asyncio
async def test_generator_end_with_loading_publishes_frame_without_that_loading() -> None:
    ended = _SteppedProvider([_snap([_load("s", 0.5)], ["r"])])
    live = _ScriptedProvider([_snap([_load("t", 0.7)])])
    stream = _usecase(("a", ended), ("z", live)).execute(StreamRunningModelsUseCaseRequest())
    frames: list[_Frame] = []
    try:
        while len(frames) < 3:
            frames.append(_as_frame(await asyncio.wait_for(anext(stream), timeout=1)))
            if frames[-1] == (["a/r"], [("z/t", 0.7, None)], False):
                break
    finally:
        await stream.aclose()
    assert frames[-1] == (["a/r"], [("z/t", 0.7, None)], False)


@pytest.mark.asyncio
async def test_sole_generator_end_with_loading_publishes_cleared_frame_then_finishes() -> None:
    frames = await _all_frames(("p", _SteppedProvider([_snap([_load("s")], ["r"])])))
    assert frames == [(["p/r"], [("p/s", None, None)], False), (["p/r"], [], False)]


@pytest.mark.asyncio
async def test_generator_end_without_loading_publishes_nothing_extra() -> None:
    frames = await _all_frames(("p", _SteppedProvider([_snap([], ["r"])])))
    assert frames == [(["p/r"], [], False)]


@pytest.mark.asyncio
async def test_reconnect_refresh_then_runtime_only_frame_is_false() -> None:
    provider = _SteppedProvider([_snap([_load("s", 0.1)], refresh=True), _snap([_load("s", 0.2)])])
    frames = await _all_frames(("p", provider))
    assert [f[2] for f in frames[:2]] == [True, False]


@pytest.mark.asyncio
async def test_pending_true_survives_progress_and_failure_updates() -> None:
    provider = _ScriptedProvider(
        [_snap([_load("s", 0.1)], refresh=True), _snap([_load("s", 0.2)]), ModelStatusSnapshot()]
    )
    assert await _first_frame(("p", provider)) == ([], [("p/s", 0.2, None)], True)


@pytest.mark.asyncio
async def test_pending_true_from_one_provider_survives_runtime_update_from_another() -> None:
    first = _ScriptedProvider([_snap([_load("a1")], refresh=True)])
    second = _ScriptedProvider([_snap([_load("z1", 0.4)])])
    assert await _first_frame(("a", first), ("z", second)) == (
        [],
        [("a/a1", None, None), ("z/z1", 0.4, None)],
        True,
    )


class _Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class _TimedProvider(_ScriptedProvider):
    """Provider setting the shared fixed clock before each snapshot; one frame per snapshot."""

    def __init__(self, clock: _Clock, steps: list[tuple[float, ModelStatusSnapshot]], *, hold: bool = False) -> None:
        super().__init__([], hold=hold)
        self._clock = clock
        self._steps = steps

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            for at, snapshot in self._steps:
                self._clock.now = at
                yield snapshot
                await asyncio.sleep(0)
                await asyncio.sleep(0)
            if self._hold:
                await asyncio.Event().wait()

        return _gen()


async def _elapsed_frames(clock: _Clock, provider: object) -> list[list[tuple[str, int | None]]]:
    registry = make_provider_registry()
    registry.register("p", provider)  # pyright: ignore[reportArgumentType]  # scripted stubs only implement streaming
    usecase = StreamRunningModelsUseCase(registry, _Invalidations(), monotonic=clock)  # pyright: ignore[reportArgumentType]  # no-op invalidation double
    return [
        [(e.model_id, e.loading_elapsed_ms) for e in r.loading_models]
        async for r in usecase.execute(StreamRunningModelsUseCaseRequest())
    ]


@pytest.mark.asyncio
async def test_elapsed_starts_at_first_observation_and_survives_progress_updates() -> None:
    clock = _Clock()
    provider = _TimedProvider(
        clock,
        [(100.0, _snap([_load("s")])), (100.25, _snap([_load("s", 0.5, "m")])), (101.9999, _snap([_load("s", 1.0)]))],
    )
    assert await _elapsed_frames(clock, provider) == [
        [("p/s", 0)],
        [("p/s", 250)],
        [("p/s", 1999)],
        [],
    ]


@pytest.mark.asyncio
async def test_elapsed_survives_retained_loading_on_failure_and_none_update() -> None:
    clock = _Clock()
    provider = _TimedProvider(clock, [(100.0, _snap([_load("s")])), (102.0, ModelStatusSnapshot())])
    assert await _elapsed_frames(clock, provider) == [[("p/s", 0)], [("p/s", 2000)], []]


@pytest.mark.asyncio
async def test_elapsed_restarts_after_model_leaves_loading() -> None:
    clock = _Clock()
    provider = _TimedProvider(
        clock,
        [
            (100.0, _snap([_load("s")])),
            (105.0, _snap([], ["s"])),
            (110.0, _snap([_load("s")])),
            (110.5, _snap([_load("s")])),
        ],
    )
    assert await _elapsed_frames(clock, provider) == [[("p/s", 0)], [], [("p/s", 0)], [("p/s", 500)], []]


@pytest.mark.asyncio
async def test_elapsed_is_tracked_per_model_and_dropped_for_models_that_disappear() -> None:
    clock = _Clock()
    provider = _TimedProvider(
        clock,
        [(100.0, _snap([_load("a")])), (101.0, _snap([_load("a"), _load("b")])), (103.0, _snap([_load("b")]))],
    )
    assert await _elapsed_frames(clock, provider) == [
        [("p/a", 0)],
        [("p/a", 1000), ("p/b", 0)],
        [("p/b", 2000)],
        [],
    ]


@pytest.mark.asyncio
async def test_elapsed_origin_is_acceptance_time_when_updates_coalesce() -> None:
    clock = _Clock()
    registry = make_provider_registry()
    registry.register("p", _ScriptedProvider([_snap([_load("s")]), _snap([_load("s", 0.5)])]))  # pyright: ignore[reportArgumentType]  # scripted stubs only implement streaming
    usecase = StreamRunningModelsUseCase(registry, _Invalidations(), monotonic=clock)  # pyright: ignore[reportArgumentType]  # no-op invalidation double
    stream = usecase.execute(StreamRunningModelsUseCaseRequest())
    try:
        frame = await asyncio.wait_for(anext(stream), timeout=1)
    finally:
        await stream.aclose()
    assert [(e.model_id, e.loading_elapsed_ms) for e in frame.loading_models] == [("p/s", 0)]


@pytest.mark.asyncio
async def test_elapsed_is_reported_for_every_entry_when_a_snapshot_repeats_a_model() -> None:
    clock = _Clock()
    provider = _TimedProvider(clock, [(100.0, _snap([_load("s")])), (101.0, _snap([_load("s", 0.1), _load("s", 0.2)]))])
    assert await _elapsed_frames(clock, provider) == [
        [("p/s", 0)],
        [("p/s", 1000), ("p/s", 1000)],
        [],
    ]
