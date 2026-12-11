"""Tests for ProviderRegistry."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.model_list_cache import ProviderModelListCache
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry, _model_ids_from_catalog
from tests.factories.provider_registry import make_provider_registry

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class StubProvider:
    """Stub LLM provider for registry tests."""

    def __init__(self, name: str) -> None:
        self.name = name

    async def get_available_models(self) -> list[Model]:
        return []

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise AssertionError(f"Unexpected complete_chat call on {self.name}")

    def stream_chat(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent]:
        raise AssertionError(f"Unexpected stream_chat call on {self.name}")

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        async def _noop() -> AsyncGenerator[ModelStatusSnapshot]:
            if _NEVER_YIELDS:
                yield ModelStatusSnapshot()

        return _noop()

    async def load_model(self, model_id: str) -> None:
        return None

    async def unload_model(self, model_id: str) -> None:
        return None

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: str | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        raise AssertionError(f"Unexpected stream_chat_from_messages call on {self.name}")


def test_register_and_get_provider() -> None:
    """ProviderRegistry should return registered providers."""
    registry = make_provider_registry()
    provider = StubProvider("openai")

    registry.register("openai", provider)

    assert registry.get("openai") is provider
    assert registry.list_provider_ids() == ["openai"]


def test_register_and_get_provider_type() -> None:
    registry = make_provider_registry()

    registry.register("llama-swap", StubProvider("llama-swap"), provider_type=ProviderType.LLAMA_SWAP)

    assert registry.get_provider_type("llama-swap") is ProviderType.LLAMA_SWAP
    assert registry.get_provider_type("missing") is None


def test_get_inactive_provider_raises() -> None:
    """ProviderRegistry.get should reject inactive providers."""
    registry = make_provider_registry()
    provider = StubProvider("openai")

    registry.register("openai", provider, is_active=False)

    with pytest.raises(AppException) as exc_info:
        registry.get("openai")

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_INACTIVE


def test_get_missing_provider_raises() -> None:
    """ProviderRegistry.get should raise when provider is missing."""
    registry = make_provider_registry()

    with pytest.raises(AppException) as exc_info:
        registry.get("missing")

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND


def test_get_any_returns_inactive_provider() -> None:
    """ProviderRegistry.get_any should return inactive providers instead of raising."""
    registry = make_provider_registry()
    provider = StubProvider("openai")

    registry.register("openai", provider, is_active=False)

    assert registry.get_any("openai") is provider


def test_get_any_missing_provider_raises() -> None:
    """ProviderRegistry.get_any should raise when provider is missing."""
    registry = make_provider_registry()

    with pytest.raises(AppException) as exc_info:
        registry.get_any("missing")

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND


def test_list_provider_ids_only_active() -> None:
    """ProviderRegistry.list_provider_ids should include only active providers."""
    registry = make_provider_registry()

    registry.register("openai", StubProvider("openai"), is_active=True)
    registry.register("anthropic", StubProvider("anthropic"), is_active=False)

    assert registry.list_provider_ids() == ["openai"]


def test_set_active_updates_state() -> None:
    """ProviderRegistry.set_active should toggle provider state."""
    registry = make_provider_registry()
    provider = StubProvider("openai")

    registry.register("openai", provider, is_active=True)
    registry.set_active("openai", False)

    with pytest.raises(AppException) as exc_info:
        registry.get("openai")

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_INACTIVE


def test_set_active_missing_provider_raises() -> None:
    """ProviderRegistry.set_active should raise when provider is missing."""
    registry = make_provider_registry()

    with pytest.raises(AppException) as exc_info:
        registry.set_active("missing", True)

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND


def test_unregister_removes_provider() -> None:
    registry = make_provider_registry()
    provider = StubProvider("openai")

    registry.register("openai", provider)
    registry.unregister("openai")

    assert registry.list_provider_ids() == []


def test_update_replaces_provider_instance() -> None:
    registry = make_provider_registry()
    provider = StubProvider("openai")
    new_provider = StubProvider("openai-new")

    registry.register("openai", provider, name="Old name")
    registry.update("openai", new_provider, name="New name", is_active=True)

    assert registry.get("openai") is new_provider
    assert registry.get_provider_name("openai") == "New name"


@pytest.mark.asyncio
async def test_resolve_async_with_unique_active_provider() -> None:
    """ProviderRegistry.resolve_async should qualify an unqualified model with the sole active provider."""
    registry = make_provider_registry()
    provider = StubProvider("openai")
    provider.get_available_models = AsyncMock(  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
        return_value=[Model(id="gpt-4o", created=0, object="model", owned_by="test")]
    )

    registry.register("openai", provider)

    model_identifier = ModelIdentifier.parse("gpt-4o")
    assert await registry.resolve_async(model_identifier) is provider


@pytest.mark.asyncio
async def test_resolve_async_with_explicit_provider() -> None:
    """ProviderRegistry.resolve_async should route explicit provider IDs."""
    registry = make_provider_registry()
    provider = StubProvider("openai")

    provider.get_available_models = AsyncMock(  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
        return_value=[Model(id="gpt-4o", created=0, object="model", owned_by="test")]
    )
    registry.register("openai", provider)

    model_identifier = ModelIdentifier.parse("openai/gpt-4o")
    assert await registry.resolve_async(model_identifier) is provider


@pytest.mark.asyncio
async def test_resolve_identifier_async_fetches_and_reuses_provider_catalog() -> None:
    registry = make_provider_registry()
    provider = StubProvider("openai")
    provider.get_available_models = AsyncMock(  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
        return_value=[Model(id="gpt-4o", created=0, object="model", owned_by="test")]
    )
    registry.register("openai", provider)

    identifier = ModelIdentifier.parse("openai/gpt-4o")
    assert await registry.resolve_identifier_async(identifier) == identifier
    assert await registry.resolve_identifier_async(identifier) == identifier
    assert await registry.resolve_async(identifier) is provider
    provider.get_available_models.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_identifier_async_rejects_unknown_model() -> None:
    registry = make_provider_registry()
    provider = StubProvider("openai")
    provider.get_available_models = AsyncMock(  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
        return_value=[Model(id="other", created=0, object="model", owned_by="test")]
    )
    registry.register("openai", provider)

    with pytest.raises(AppException) as exc_info:
        await registry.resolve_identifier_async(ModelIdentifier.parse("openai/gpt-4o"))

    assert exc_info.value.error_code is ProviderErrorCode.MODEL_NOT_FOUND


@pytest.mark.asyncio
async def test_resolve_identifier_async_sees_models_after_cache_invalidation() -> None:
    cache = ProviderModelListCache()
    registry = ProviderRegistry(cache)
    models: list[Model] = []
    provider = StubProvider("openai")

    async def get_models() -> list[Model]:
        return models

    provider.get_available_models = get_models  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
    registry.register("openai", provider)
    identifier = ModelIdentifier.parse("openai/gpt-4o")

    with pytest.raises(AppException) as exc_info:
        await registry.resolve_identifier_async(identifier)
    assert exc_info.value.error_code is ProviderErrorCode.MODEL_NOT_FOUND

    models.append(Model(id="gpt-4o", created=0, object="model", owned_by="test"))
    cache.invalidate("openai")

    assert await registry.resolve_identifier_async(identifier) == identifier


@pytest.mark.asyncio
async def test_resolve_identifier_async_retries_with_replaced_provider_after_invalidation() -> None:
    cache = ProviderModelListCache()
    registry = ProviderRegistry(cache)
    started = asyncio.Event()

    class BlockingProvider(StubProvider):
        async def get_available_models(self) -> list[Model]:
            started.set()
            await asyncio.Event().wait()
            return []

    old_provider = BlockingProvider("old")
    new_provider = StubProvider("new")
    new_provider.get_available_models = AsyncMock(  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
        return_value=[Model(id="gpt-4o", created=0, object="model", owned_by="test")]
    )
    registry.register("openai", old_provider)
    identifier = ModelIdentifier.parse("openai/gpt-4o")

    resolution = asyncio.create_task(registry.resolve_identifier_async(identifier))
    await started.wait()
    registry.update("openai", new_provider)
    cache.invalidate("openai")

    assert await resolution == identifier
    new_provider.get_available_models.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_identifier_async_propagates_provider_error_and_reuses_failure_cooldown() -> None:
    registry = make_provider_registry()
    provider = StubProvider("openai")
    provider.get_available_models = AsyncMock(  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
        side_effect=AppException(ProviderErrorCode.UPSTREAM_RESPONSE_INVALID, "catalog unavailable")
    )
    registry.register("openai", provider)
    identifier = ModelIdentifier.parse("openai/gpt-4o")

    for _ in range(2):
        with pytest.raises(AppException) as exc_info:
            await registry.resolve_identifier_async(identifier)
        assert exc_info.value.error_code is ProviderErrorCode.UPSTREAM_RESPONSE_INVALID
    provider.get_available_models.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_async_propagates_catalog_failure() -> None:
    registry = make_provider_registry()
    provider = StubProvider("openai")

    async def failing_catalog() -> list[Model]:
        raise RuntimeError("catalog unavailable")

    provider.get_available_models = failing_catalog  # pyright: ignore[reportAttributeAccessIssue]  # test replaces provider catalog method
    registry.register("openai", provider)

    with pytest.raises(RuntimeError, match="catalog unavailable"):
        await registry.resolve_async(ModelIdentifier.parse("openai/gpt-4o"))


def test_model_ids_from_catalog_handles_non_lists_and_models_without_ids() -> None:
    assert _model_ids_from_catalog("not-a-list") == frozenset()
    assert _model_ids_from_catalog(
        [SimpleNamespace(), Model(id="gpt-4o", created=0, object="model", owned_by="test")]
    ) == frozenset({"gpt-4o"})
