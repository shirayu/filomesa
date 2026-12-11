"""Paused-model aggregation in StreamRunningModelsUseCase."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import pytest

from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.usecase.chat.stream_running_models import (
    StreamRunningModelsUseCase,
    StreamRunningModelsUseCaseRequest,
)
from tests.unit.usecase.chat.test_stream_running_models import (
    _as_snapshot,  # pyright: ignore[reportPrivateUsage]  # reuse the sibling module's provider doubles
    _ManagementProvider,  # pyright: ignore[reportPrivateUsage]  # reuse the sibling module's provider doubles
    _registry,  # pyright: ignore[reportPrivateUsage]  # reuse the sibling module's provider doubles
    _usecase,  # pyright: ignore[reportPrivateUsage]  # reuse the sibling module's provider doubles
)


class _HoldOpenProvider(_ManagementProvider):
    """Provider that yields its snapshots and then keeps its stream open, like a live upstream."""

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            for snapshot in self._sequences:
                yield _as_snapshot(snapshot)
            await asyncio.Event().wait()

        return _gen()


class _DisconnectingProvider(_ManagementProvider):
    """Provider that closes after its pause frame when the test releases it."""

    def __init__(self) -> None:
        super().__init__([ModelStatusSnapshot(paused_model_ids=["a"])])
        self.disconnect = asyncio.Event()

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            yield _as_snapshot(self._sequences[0])
            await self.disconnect.wait()

        return _gen()


async def _first_frame(usecase: StreamRunningModelsUseCase) -> Any:
    stream = usecase.execute(StreamRunningModelsUseCaseRequest())
    try:
        async with asyncio.timeout(5):
            return await anext(stream)
    finally:
        await stream.aclose()


@pytest.mark.asyncio
async def test_paused_models_are_qualified_with_the_provider() -> None:
    provider = _HoldOpenProvider([ModelStatusSnapshot(ready_model_ids=["a"], paused_model_ids=["b", "a"])])
    frame = await _first_frame(_usecase(_registry(("p", provider))))
    assert frame.paused_models == ["p/a", "p/b"]


@pytest.mark.asyncio
async def test_resume_snapshot_replaces_the_paused_models_of_that_provider_only() -> None:
    paused = ModelStatusSnapshot(paused_model_ids=["a"], catalog_refresh_required=True)
    resumed = _HoldOpenProvider([paused, ModelStatusSnapshot(paused_model_ids=[])])
    still_paused = _HoldOpenProvider([paused])
    frame = await _first_frame(_usecase(_registry(("p", resumed), ("q", still_paused))))
    assert frame.paused_models == ["q/a"]


@pytest.mark.asyncio
async def test_disconnect_snapshot_clears_paused_models_from_public_stream() -> None:
    provider = _DisconnectingProvider()
    other_provider = _HoldOpenProvider([])
    stream = _usecase(_registry(("p", provider), ("q", other_provider))).execute(StreamRunningModelsUseCaseRequest())
    try:
        async with asyncio.timeout(5):
            paused_frame = await anext(stream)
            provider.disconnect.set()
            disconnected_frame = await anext(stream)
    finally:
        await stream.aclose()

    assert paused_frame.paused_models == ["p/a"]
    assert disconnected_frame.paused_models == []
