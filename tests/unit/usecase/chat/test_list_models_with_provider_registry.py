"""Tests for ListModelsUseCase with provider registry."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx2
import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.model_list_cache import ProviderModelListCache
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.chat import list_models as list_models_module
from filomesa.usecase.chat.list_models import ListModelsUseCase, ListModelsUseCaseRequest
from filomesa.usecase.provider.update import UpdateProviderUseCase, UpdateProviderUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import UnexpectedProviderStreaming
from tests.unit.stubs.domain_services import StubChatService
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class StubProvider(UnexpectedProviderStreaming):
    """Stub provider that returns models or raises errors."""

    def __init__(
        self,
        models: list[Any] | None = None,
        error: AppException | None = None,
        supports_model_management: bool = False,
        supports_litellm_catalog: bool = False,
    ) -> None:
        self._models = models or []
        self._error = error
        self.supports_model_management = supports_model_management
        self.supports_litellm_catalog = supports_litellm_catalog
        self.started_event: asyncio.Event | None = None
        self.release_event: asyncio.Event | None = None
        self.call_count = 0

    async def get_available_models(self) -> list[Any]:
        self.call_count += 1
        if self.started_event is not None:
            self.started_event.set()
        if self.release_event is not None:
            await self.release_event.wait()
        if self._error is not None:
            raise self._error
        return list(self._models)

    def set_models(self, models: list[Any]) -> None:
        self._models = models

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise AssertionError("Unexpected complete_chat call")

    def stream_chat(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent]:
        raise AssertionError("Unexpected stream_chat call")

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _noop() -> AsyncGenerator[ModelStatusSnapshot]:
            if _NEVER_YIELDS:
                yield ModelStatusSnapshot()

        return _noop()

    async def load_model(self, model_id: str) -> None:
        return None

    async def unload_model(self, model_id: str) -> None:
        return None


@pytest.fixture
def chat_domain_service(chat_service_stub: StubChatService) -> ChatDomainService:
    return ChatDomainService(chat_service_stub)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


def _request(user_id: uuid.UUID) -> ListModelsUseCaseRequest:
    return ListModelsUseCaseRequest(user_id=user_id)


def _usecase(
    chat_domain_service: ChatDomainService,
    registry: ProviderRegistry,
    uow: StubUnitOfWork | None = None,
    provider_model_list_cache: ProviderModelListCache | None = None,
) -> ListModelsUseCase:
    return ListModelsUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        unit_of_work=uow or StubUnitOfWork(),
        provider_model_list_cache=provider_model_list_cache,
    )


def _model(model_id: str, *, meta: dict[str, object] | None = None) -> Model:
    model = Model(id=model_id, created=123456, object="model", owned_by="test")
    return model.model_copy(update={"meta": meta}) if meta is not None else model


@pytest.mark.asyncio
async def test_list_models_with_no_active_provider_returns_empty_result(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    result = await _usecase(chat_domain_service, make_provider_registry()).execute(_request(user_id))

    assert result.models == []
    assert result.partial_errors is None


class FakeModelNoCopy:
    """Fake model without model_copy to exercise fallback path."""

    def __init__(self, model_id: str) -> None:
        self.id = model_id

    def model_dump(self) -> dict[str, object]:
        return {
            "id": self.id,
            "created": 123456,
            "object": "model",
            "owned_by": "test",
        }


@pytest.mark.asyncio
async def test_list_models_with_registry_qualifies_model_ids(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[_model("gpt-4o")]))

    usecase = _usecase(chat_domain_service, registry)

    result = await usecase.execute(_request(user_id))

    assert [model.id for model in result.models] == ["openai/gpt-4o"]
    assert [model.model_dump()["provider_id"] for model in result.models] == ["openai"]
    assert result.partial_errors is None


@pytest.mark.asyncio
async def test_list_models_attaches_model_management_capability(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    registry = make_provider_registry()
    registry.register(
        "swap",
        StubProvider(models=[_model("managed")], supports_model_management=True),
    )
    registry.register("openai", StubProvider(models=[_model("unmanaged")]))

    result = await _usecase(chat_domain_service, registry).execute(_request(user_id))

    capabilities = {model.id: getattr(model, "supports_model_management", False) for model in result.models}
    assert capabilities == {"swap/managed": True, "openai/unmanaged": False}


@pytest.mark.asyncio
async def test_list_models_with_registry_attaches_llama_swap_model_family_and_size(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    registry = make_provider_registry()
    registry.register(
        "primary",
        StubProvider(
            models=[
                _model(
                    "opaque-model-1",
                    meta={"llamaswap": {"model_family": "gemma-4-31b", "estimated_vram_bytes": 30_494_267_802}},
                ),
                _model(
                    "opaque-model-2",
                    meta={"llamaswap": {"model_family": "gemma-4-12b", "estimated_vram_bytes": 12_884_901_888}},
                ),
                _model("gpt-4o"),
            ]
        ),
        provider_type=ProviderType.LLAMA_SWAP,
    )

    usecase = _usecase(chat_domain_service, registry)

    result = await usecase.execute(_request(user_id))

    families = {m.id: getattr(m, "model_family", None) for m in result.models}
    assert families["primary/opaque-model-1"] == "gemma-4-31b"
    assert families["primary/opaque-model-2"] == "gemma-4-12b"
    assert families["primary/gpt-4o"] is None
    assert getattr(result.models[0], "provider_type", None) is ProviderType.LLAMA_SWAP


@pytest.mark.asyncio
async def test_list_models_with_registry_collects_partial_errors(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[_model("gpt-4o")]))
    registry.register(
        "anthropic",
        StubProvider(error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")),
        is_active=True,
    )

    usecase = _usecase(chat_domain_service, registry)

    result = await usecase.execute(_request(user_id))

    assert [model.id for model in result.models] == ["openai/gpt-4o"]
    assert result.partial_errors is not None
    assert any("anthropic" in error for error in result.partial_errors)


@pytest.mark.asyncio
async def test_list_models_fetches_providers_concurrently(
    chat_domain_service: ChatDomainService,
    user_id: uuid.UUID,
) -> None:
    slow_provider = StubProvider(models=[_model("slow")])
    slow_provider.started_event = asyncio.Event()
    slow_provider.release_event = asyncio.Event()
    fast_provider = StubProvider(models=[_model("fast")])
    fast_provider.started_event = asyncio.Event()
    registry = make_provider_registry()
    registry.register("slow", slow_provider)
    registry.register("fast", fast_provider)
    usecase = _usecase(chat_domain_service, registry)

    execution = asyncio.create_task(usecase.execute(_request(user_id)))
    try:
        await asyncio.wait_for(fast_provider.started_event.wait(), timeout=1.0)
    finally:
        slow_provider.release_event.set()
    result = await execution

    assert [model.id for model in result.models] == ["slow/slow", "fast/fast"]


@pytest.mark.asyncio
async def test_list_models_concurrent_requests_share_provider_fetch(
    chat_domain_service: ChatDomainService,
    user_id: uuid.UUID,
) -> None:
    provider = StubProvider(models=[_model("shared")])
    provider.started_event = asyncio.Event()
    provider.release_event = asyncio.Event()
    registry = make_provider_registry()
    registry.register("openai", provider)
    cache = ProviderModelListCache()
    first = _usecase(chat_domain_service, registry, provider_model_list_cache=cache)
    second = ListModelsUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        unit_of_work=StubUnitOfWork(),
        provider_model_list_cache=cache,
    )
    first_task = asyncio.create_task(first.execute(_request(user_id)))
    await asyncio.wait_for(provider.started_event.wait(), timeout=1.0)
    second_task = asyncio.create_task(second.execute(_request(user_id)))
    await asyncio.sleep(0)
    provider.release_event.set()

    first_result, second_result = await asyncio.gather(first_task, second_task)

    assert provider.call_count == 1
    assert [model.id for model in first_result.models] == ["openai/shared"]
    assert [model.id for model in second_result.models] == ["openai/shared"]


@pytest.mark.asyncio
async def test_list_models_refreshes_after_ttl_and_preserves_partial_errors_during_cooldown(
    chat_domain_service: ChatDomainService,
    user_id: uuid.UUID,
) -> None:
    now = 0.0
    successful_provider = StubProvider(models=[_model("cached")])
    failing_provider = StubProvider(error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive"))
    registry = make_provider_registry()
    registry.register("openai", successful_provider)
    registry.register("broken", failing_provider)
    cache = ProviderModelListCache(
        ttl_seconds=10.0,
        failure_cooldown_seconds=2.0,
        clock=lambda: now,
    )
    usecase = ListModelsUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        unit_of_work=StubUnitOfWork(),
        provider_model_list_cache=cache,
    )

    first = await usecase.execute(_request(user_id))
    second = await usecase.execute(_request(user_id))
    now = 11.0
    third = await usecase.execute(_request(user_id))

    assert [model.id for model in first.models] == ["openai/cached"]
    assert [model.id for model in second.models] == ["openai/cached"]
    assert [model.id for model in third.models] == ["openai/cached"]
    assert first.partial_errors == ["broken: Provider is inactive"]
    assert second.partial_errors == ["broken: Provider is inactive"]
    assert third.partial_errors == ["broken: Provider is inactive"]
    assert successful_provider.call_count == 2
    assert failing_provider.call_count == 2


@pytest.mark.asyncio
async def test_list_models_drops_cache_after_provider_replacement(
    chat_domain_service: ChatDomainService,
    user_id: uuid.UUID,
) -> None:
    old_provider = StubProvider(models=[_model("old")])
    new_provider = StubProvider(models=[_model("new")])
    registry = make_provider_registry()
    registry.register("openai", old_provider)
    cache = ProviderModelListCache()
    usecase = ListModelsUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        unit_of_work=StubUnitOfWork(),
        provider_model_list_cache=cache,
    )

    first = await usecase.execute(_request(user_id))
    registry.update("openai", new_provider, is_active=True)
    cache.invalidate("openai")
    second = await usecase.execute(_request(user_id))

    assert [model.id for model in first.models] == ["openai/old"]
    assert [model.id for model in second.models] == ["openai/new"]
    assert old_provider.call_count == 1
    assert new_provider.call_count == 1


@pytest.mark.asyncio
async def test_in_flight_provider_replacement_retries_the_entire_provider_snapshot(
    chat_domain_service: ChatDomainService,
    user_id: uuid.UUID,
) -> None:
    old_provider = StubProvider(models=[_model("old")], supports_model_management=True)
    old_provider.started_event = asyncio.Event()
    old_provider.release_event = asyncio.Event()
    new_provider = StubProvider(models=[_model("new")], supports_model_management=False)
    registry = make_provider_registry()
    registry.register(
        "provider",
        old_provider,
        name="Old provider",
        provider_type=ProviderType.LLAMA_SWAP,
    )
    cache = ProviderModelListCache()
    list_models = _usecase(chat_domain_service, registry, provider_model_list_cache=cache)
    provider_uow = StubUnitOfWork()
    existing = ProviderConfig(
        id="provider",
        name="Old provider",
        provider_type=ProviderType.LLAMA_SWAP,
        base_url="https://old.example.com",
    )
    await provider_uow.provider_config_command.create(existing, None)

    result_task = asyncio.create_task(list_models.execute(_request(user_id)))
    await asyncio.wait_for(old_provider.started_event.wait(), timeout=1.0)
    async with httpx2.AsyncClient():
        update_provider = UpdateProviderUseCase(
            unit_of_work=provider_uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: new_provider,
            provider_model_list_cache=cache,
        )
        await update_provider.execute(
            UpdateProviderUseCaseRequest(
                provider_id="provider",
                name="New provider",
                provider_type=ProviderType.OPENAI_COMPATIBLE,
                base_url="https://new.example.com",
            )
        )

    result = await result_task

    assert [model.id for model in result.models] == ["provider/new"]
    assert result.models[0].model_dump()["provider_name"] == "New provider"
    assert result.models[0].model_dump()["provider_type"] == ProviderType.OPENAI_COMPATIBLE
    assert result.models[0].model_dump()["supports_model_management"] is False


@pytest.mark.asyncio
async def test_provider_replacement_during_qualification_retries_the_snapshot(
    chat_domain_service: ChatDomainService,
    user_id: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old_provider = StubProvider(models=[_model("old")], supports_model_management=True)
    new_provider = StubProvider(models=[_model("new")], supports_model_management=False)
    registry = make_provider_registry()
    registry.register("provider", old_provider, provider_type=ProviderType.LLAMA_SWAP)
    cache = ProviderModelListCache()
    usecase = _usecase(chat_domain_service, registry, provider_model_list_cache=cache)
    qualification_started = asyncio.Event()
    release_qualification = asyncio.Event()
    original_resolver = list_models_module.resolve_model_capability_resolution_for_model
    resolver_calls = 0

    async def controlled_resolver(*args: Any, **kwargs: Any):
        nonlocal resolver_calls
        resolver_calls += 1
        if resolver_calls == 1:
            qualification_started.set()
            await release_qualification.wait()
        return await original_resolver(*args, **kwargs)

    monkeypatch.setattr(list_models_module, "resolve_model_capability_resolution_for_model", controlled_resolver)
    result_task = asyncio.create_task(usecase.execute(_request(user_id)))
    await asyncio.wait_for(qualification_started.wait(), timeout=1.0)
    cache.invalidate("provider")
    registry.update("provider", new_provider, provider_type=ProviderType.OPENAI_COMPATIBLE)
    release_qualification.set()

    result = await result_task

    assert [model.id for model in result.models] == ["provider/new"]
    assert result.models[0].model_dump()["provider_type"] == ProviderType.OPENAI_COMPATIBLE
    assert result.models[0].model_dump()["supports_model_management"] is False


@pytest.mark.asyncio
async def test_list_models_with_registry_multiple_providers(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[_model("gpt-4o")]))
    registry.register("anthropic", StubProvider(models=[_model("claude-3-opus")]))

    usecase = _usecase(chat_domain_service, registry)

    result = await usecase.execute(_request(user_id))

    assert {model.id for model in result.models} == {"openai/gpt-4o", "anthropic/claude-3-opus"}


@pytest.mark.asyncio
async def test_list_models_with_registry_fallback_model_copy(
    chat_domain_service: ChatDomainService, user_id: uuid.UUID
) -> None:
    registry = make_provider_registry()
    registry.register(
        "openai",
        StubProvider(models=[FakeModelNoCopy("gpt-4o")]),
    )

    usecase = _usecase(chat_domain_service, registry)

    result = await usecase.execute(_request(user_id))

    assert [model.id for model in result.models] == ["openai/gpt-4o"]
    assert result.models[0].model_dump()["provider_id"] == "openai"
    assert getattr(result.models[0], "model_family", None) is None
