"""Provider mutation acceptance tests for cached model discovery."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncGenerator

import httpx2
import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.model_list_cache import ProviderModelListCache
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.chat.list_models import ListModelsUseCase, ListModelsUseCaseRequest
from filomesa.usecase.chat.stream_running_models import StreamRunningModelsUseCase, StreamRunningModelsUseCaseRequest
from filomesa.usecase.provider.create import CreateProviderUseCase, CreateProviderUseCaseRequest
from filomesa.usecase.provider.delete import DeleteProviderUseCase, DeleteProviderUseCaseRequest
from filomesa.usecase.provider.update import UpdateProviderUseCase, UpdateProviderUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.domain_services import StubChatService
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_models_with_provider_registry import StubProvider


def _model(model_id: str) -> Model:
    return Model(id=model_id, created=123456, object="model", owned_by="test")


def _list_models(registry: ProviderRegistry, cache: ProviderModelListCache) -> ListModelsUseCase:
    return ListModelsUseCase(
        chat_domain_service=ChatDomainService(StubChatService()),
        provider_registry=registry,
        unit_of_work=StubUnitOfWork(),
        provider_model_list_cache=cache,
    )


def _request() -> ListModelsUseCaseRequest:
    return ListModelsUseCaseRequest(user_id=uuid.uuid4())


async def _store_provider(uow: StubUnitOfWork, *, name: str = "Provider") -> None:
    await uow.provider_config_command.create(
        ProviderConfig(
            id="provider",
            name=name,
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            base_url="https://example.com",
        ),
        None,
    )


@pytest.mark.asyncio
async def test_provider_rename_updates_qualified_models_after_cache_invalidation() -> None:
    provider = StubProvider(models=[_model("model")])
    registry = make_provider_registry()
    registry.register(
        "provider",
        provider,
        name="Old name",
        provider_type=ProviderType.OPENAI_COMPATIBLE,
    )
    cache = ProviderModelListCache()
    list_models = _list_models(registry, cache)
    provider_uow = StubUnitOfWork()
    await _store_provider(provider_uow, name="Old name")

    first = await list_models.execute(_request())
    async with httpx2.AsyncClient():
        update_provider = UpdateProviderUseCase(
            unit_of_work=provider_uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: provider,
            provider_model_list_cache=cache,
        )
        await update_provider.execute(UpdateProviderUseCaseRequest(provider_id="provider", name="New name"))
    second = await list_models.execute(_request())

    assert first.models[0].model_dump()["provider_name"] == "Old name"
    assert second.models[0].model_dump()["provider_name"] == "New name"
    assert provider.call_count == 2


@pytest.mark.asyncio
async def test_provider_reactivation_fetches_models_after_cache_invalidation() -> None:
    provider = StubProvider(models=[_model("old")])
    registry = make_provider_registry()
    registry.register("provider", provider, is_active=True)
    cache = ProviderModelListCache()
    list_models = _list_models(registry, cache)
    provider_uow = StubUnitOfWork()
    await _store_provider(provider_uow)

    first = await list_models.execute(_request())
    async with httpx2.AsyncClient():
        update_provider = UpdateProviderUseCase(
            unit_of_work=provider_uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: provider,
            provider_model_list_cache=cache,
        )
        await update_provider.execute(UpdateProviderUseCaseRequest(provider_id="provider", is_active=False))
        provider.set_models([_model("new")])
        await update_provider.execute(UpdateProviderUseCaseRequest(provider_id="provider", is_active=True))
    second = await list_models.execute(_request())

    assert [model.id for model in first.models] == ["provider/old"]
    assert [model.id for model in second.models] == ["provider/new"]
    assert provider.call_count == 2


@pytest.mark.asyncio
async def test_recreated_provider_id_does_not_reuse_deleted_provider_cache() -> None:
    old_provider = StubProvider(models=[_model("old")])
    new_provider = StubProvider(models=[_model("new")])
    registry = make_provider_registry()
    registry.register("provider", old_provider)
    cache = ProviderModelListCache()
    list_models = _list_models(registry, cache)
    provider_uow = StubUnitOfWork()
    await _store_provider(provider_uow, name="Old provider")

    first = await list_models.execute(_request())
    delete_provider = DeleteProviderUseCase(
        unit_of_work=provider_uow,
        provider_registry=registry,
        provider_model_list_cache=cache,
    )
    await delete_provider.execute(DeleteProviderUseCaseRequest(provider_id="provider"))
    async with httpx2.AsyncClient():
        create_provider = CreateProviderUseCase(
            unit_of_work=provider_uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: new_provider,
            provider_model_list_cache=cache,
        )
        await create_provider.execute(
            CreateProviderUseCaseRequest(
                id="provider",
                name="New provider",
                provider_type=ProviderType.OPENAI_COMPATIBLE,
                base_url="https://new.example.com",
            )
        )
    second = await list_models.execute(_request())

    assert [model.id for model in first.models] == ["provider/old"]
    assert [model.id for model in second.models] == ["provider/new"]
    assert old_provider.call_count == 1
    assert new_provider.call_count == 1


class _StreamingStubProvider(StubProvider):
    """Provider whose status stream emits one initial refresh obligation."""

    def __init__(self, models: list[Model]) -> None:
        super().__init__(models=models, supports_model_management=True)

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _gen() -> AsyncGenerator[ModelStatusSnapshot]:
            yield ModelStatusSnapshot(ready_model_ids=[], catalog_refresh_required=True)

        return _gen()


@pytest.mark.asyncio
async def test_stream_initial_snapshot_invalidates_in_flight_fetch_and_retry_returns_current_models() -> None:
    provider = _StreamingStubProvider(models=[_model("old")])
    provider.started_event = asyncio.Event()
    provider.release_event = asyncio.Event()
    registry = make_provider_registry()
    registry.register("provider", provider)
    cache = ProviderModelListCache()
    list_models = _list_models(registry, cache)

    list_task = asyncio.create_task(list_models.execute(_request()))
    await asyncio.wait_for(provider.started_event.wait(), timeout=1)
    assert provider.call_count == 1

    # A second browser connection's initial snapshot invalidates the shared cache mid-fetch.
    provider.set_models([_model("new")])
    stream = StreamRunningModelsUseCase(registry, cache)
    frames = [frame async for frame in stream.execute(StreamRunningModelsUseCaseRequest())]
    assert [frame.catalog_refresh_required for frame in frames] == [True]

    provider.release_event.set()
    response = await asyncio.wait_for(list_task, timeout=1)

    assert [model.id for model in response.models] == ["provider/new"]
    assert provider.call_count == 2
