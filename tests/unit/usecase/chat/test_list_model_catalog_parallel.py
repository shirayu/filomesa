"""Concurrency and ordering guarantees for provider catalog aggregation."""

from __future__ import annotations

import asyncio

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.chat.list_model_catalog import ListModelCatalogUseCase
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_model_catalog import _model
from tests.unit.usecase.chat.test_list_model_catalog_support import StubProvider


class _BarrierProvider(StubProvider):
    def __init__(
        self,
        provider_id: str,
        models: list[Model],
        started: list[str],
        release: asyncio.Event,
        *,
        error: AppException | None = None,
    ) -> None:
        super().__init__(models=models)
        self._provider_id = provider_id
        self._models = models
        self._started = started
        self._release = release
        self._error = error

    async def get_available_models(self) -> list[Model]:
        self._started.append(self._provider_id)
        if len(self._started) == 3:
            self._release.set()
        await self._release.wait()
        if self._error is not None:
            raise self._error
        return self._models


@pytest.mark.asyncio
async def test_provider_catalogs_start_together_and_keep_registry_order_with_partial_errors() -> None:
    registry = make_provider_registry()
    started: list[str] = []
    release = asyncio.Event()
    registry.register("first", _BarrierProvider("first", [_model("first-model")], started, release))
    registry.register(
        "broken",
        _BarrierProvider(
            "broken",
            [],
            started,
            release,
            error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive"),
        ),
    )
    registry.register("third", _BarrierProvider("third", [_model("third-model")], started, release))
    usecase = ListModelCatalogUseCase(StubUnitOfWork(), registry)

    appearances, errors = await asyncio.wait_for(usecase._list_provider_appearances(ModelSelectorSettings()), timeout=1)

    assert started == ["first", "broken", "third"]
    assert [appearance.provider_local_id for _, appearance in appearances] == ["first-model", "third-model"]
    assert [(error.provider_id, error.message) for error in errors] == [("broken", "Provider is inactive")]


@pytest.mark.asyncio
async def test_non_application_provider_exception_propagates() -> None:
    registry = make_provider_registry()
    release = asyncio.Event()
    release.set()

    class BrokenProvider(_BarrierProvider):
        async def get_available_models(self) -> list[Model]:
            await super().get_available_models()
            raise RuntimeError("provider implementation failed")

    registry.register("broken", BrokenProvider("broken", [], [], release))
    usecase = ListModelCatalogUseCase(StubUnitOfWork(), registry)

    with pytest.raises(RuntimeError, match="provider implementation failed"):
        await usecase._list_provider_appearances(ModelSelectorSettings())


@pytest.mark.asyncio
async def test_cancelling_catalog_listing_cancels_all_provider_calls() -> None:
    registry = make_provider_registry()
    started: list[str] = []
    cancelled: list[str] = []
    both_started = asyncio.Event()

    class WaitingProvider(StubProvider):
        def __init__(self, provider_id: str) -> None:
            super().__init__(models=[])
            self._provider_id = provider_id

        async def get_available_models(self) -> list[Model]:
            started.append(self._provider_id)
            if len(started) == 2:
                both_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.append(self._provider_id)
            return []

    registry.register("first", WaitingProvider("first"))
    registry.register("second", WaitingProvider("second"))
    usecase = ListModelCatalogUseCase(StubUnitOfWork(), registry)
    listing = asyncio.create_task(usecase._list_provider_appearances(ModelSelectorSettings()))
    await asyncio.wait_for(both_started.wait(), timeout=1)

    listing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await listing

    assert started == ["first", "second"]
    assert cancelled == ["first", "second"]
