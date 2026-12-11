"""Tests for UpdateProviderUseCase."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from unittest.mock import MagicMock

import httpx2
import pytest
from pydantic import SecretStr

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.provider.update import UpdateProviderUseCase, UpdateProviderUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import UnexpectedProviderStreaming
from tests.unit.stubs.provider_config_repositories import (
    StubProviderConfigCommandRepository,
    StubProviderConfigQueryRepository,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class DummyProvider(UnexpectedProviderStreaming):
    """Minimal provider stub for registry updates."""

    async def get_available_models(self) -> list[Model]:
        return []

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


class TrackingProviderConfigQueryRepository(StubProviderConfigQueryRepository):
    """Query repository that tracks API key retrieval."""

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__()
        self._api_key = api_key
        self.get_api_key_calls = 0

    async def get_api_key(self, provider_id: str) -> str | None:
        self.get_api_key_calls += 1
        return self._api_key


class TrackingUnitOfWork(StubUnitOfWork):
    """Unit of work with tracking provider config query repo."""

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__()
        self._provider_config_query = TrackingProviderConfigQueryRepository(api_key)
        self._provider_config_command = StubProviderConfigCommandRepository(self._provider_config_query)

    @property
    def provider_config_query(self) -> TrackingProviderConfigQueryRepository:
        return self._provider_config_query


@pytest.mark.asyncio
async def test_update_provider_updates_registry() -> None:
    """Updating a provider persists the config and refreshes its registry entry."""
    uow = StubUnitOfWork()
    registry = make_provider_registry()

    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    await uow.provider_config_command.create(existing, None)
    registry.register(existing.id, DummyProvider(), is_active=True)
    cache = MagicMock(spec=ProviderModelListCacheInterface)

    def assert_invalidation_after_commit(provider_id: str) -> None:
        assert provider_id == existing.id
        uow.assert_committed()

    cache.invalidate.side_effect = assert_invalidation_after_commit

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
            provider_model_list_cache=cache,
        )

        request = UpdateProviderUseCaseRequest(provider_id=existing.id)

        result = await usecase.execute(request)

    assert result.provider.id == existing.id
    cache.invalidate.assert_called_once_with(existing.id)


@pytest.mark.asyncio
async def test_update_streaming_timeouts_persists_before_registry_rebuild() -> None:
    uow = StubUnitOfWork()
    registry = make_provider_registry()
    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
    )
    await uow.provider_config_command.create(existing, None)
    registry.register(existing.id, DummyProvider(), is_active=True)
    built_configs: list[ProviderConfig] = []

    def build_provider(config: ProviderConfig, api_key: str | None) -> DummyProvider:
        uow.assert_committed()
        built_configs.append(config)
        return DummyProvider()

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=build_provider,
        )
        result = await usecase.execute(
            UpdateProviderUseCaseRequest(
                provider_id=existing.id,
                stream_first_token_timeout_seconds=45,
                stream_inter_chunk_timeout_seconds=12,
            )
        )

    assert result.provider.stream_first_token_timeout_seconds == 45
    assert result.provider.stream_inter_chunk_timeout_seconds == 12
    assert built_configs == [result.provider]
    registry_entry = registry.get_any(existing.id)
    assert registry_entry is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(("initial_active", "requested_active"), [(True, False), (False, True)])
async def test_update_provider_active_state_invalidates_after_commit(
    initial_active: bool,
    requested_active: bool,
) -> None:
    uow = StubUnitOfWork()
    registry = make_provider_registry()
    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=initial_active,
    )
    await uow.provider_config_command.create(existing, None)
    registry.register(existing.id, DummyProvider(), is_active=initial_active)
    cache = MagicMock(spec=ProviderModelListCacheInterface)

    def assert_invalidation_after_commit(provider_id: str) -> None:
        assert provider_id == existing.id
        uow.assert_committed()

    cache.invalidate.side_effect = assert_invalidation_after_commit

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
            provider_model_list_cache=cache,
        )
        await usecase.execute(UpdateProviderUseCaseRequest(provider_id=existing.id, is_active=requested_active))

    assert (existing.id in registry.list_provider_ids()) is requested_active
    cache.invalidate.assert_called_once_with(existing.id)


@pytest.mark.asyncio
async def test_update_provider_rebuild_uses_existing_api_key() -> None:
    """When api_key is not updated, the stored key should be used for rebuild."""
    uow = TrackingUnitOfWork(api_key="stored-key")
    registry = make_provider_registry()

    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    await uow.provider_config_command.create(existing, None)

    captured_api_keys: list[str | None] = []

    def provider_factory(config: ProviderConfig, api_key: str | None) -> DummyProvider:
        captured_api_keys.append(api_key)
        return DummyProvider()

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=provider_factory,
        )

        request = UpdateProviderUseCaseRequest(
            provider_id=existing.id,
            base_url="https://new.example.com",
        )

        result = await usecase.execute(request)

    assert result.provider.base_url == "https://new.example.com"
    query_repo = uow.provider_config_query
    assert query_repo.get_api_key_calls == 1
    assert captured_api_keys == ["stored-key"]


@pytest.mark.asyncio
async def test_update_provider_rebuild_uses_new_api_key() -> None:
    """When api_key is updated, the new key should be used for rebuild."""
    uow = TrackingUnitOfWork(api_key="stored-key")
    registry = make_provider_registry()

    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    await uow.provider_config_command.create(existing, None)

    captured_api_keys: list[str | None] = []

    def provider_factory(config: ProviderConfig, api_key: str | None) -> DummyProvider:
        captured_api_keys.append(api_key)
        return DummyProvider()

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=provider_factory,
        )

        request = UpdateProviderUseCaseRequest(
            provider_id=existing.id,
            api_key=SecretStr("new-key"),
        )

        await usecase.execute(request)

    assert captured_api_keys == ["new-key"]


@pytest.mark.asyncio
async def test_update_provider_reserved_id_raises() -> None:
    """Updating a config with reserved ID should raise RESERVED_PROVIDER_ID."""
    uow = StubUnitOfWork()
    registry = make_provider_registry()

    invalid = ProviderConfig.model_construct(
        id="default",
        name="Invalid",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    query_repo = uow.provider_config_query
    query_repo._store(invalid)

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
        )

        request = UpdateProviderUseCaseRequest(provider_id=invalid.id, name="Updated")

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(request)

    assert exc_info.value.error_code == ProviderErrorCode.RESERVED_PROVIDER_ID


@pytest.mark.asyncio
async def test_update_provider_missing_raises() -> None:
    """Updating a missing provider should raise PROVIDER_NOT_FOUND."""
    uow = StubUnitOfWork()
    registry = make_provider_registry()
    cache = MagicMock(spec=ProviderModelListCacheInterface)

    async with httpx2.AsyncClient():
        usecase = UpdateProviderUseCase(
            unit_of_work=uow,
            provider_registry=registry,
            provider_factory=lambda config, api_key: DummyProvider(),
            provider_model_list_cache=cache,
        )

        request = UpdateProviderUseCaseRequest(provider_id="missing", name="Updated")

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(request)

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND
    cache.invalidate.assert_not_called()


def test_select_updated_config_returns_existing_when_fields_empty() -> None:
    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    request = UpdateProviderUseCaseRequest.model_construct(provider_id=existing.id, _fields_set=set())

    updated = UpdateProviderUseCase._select_updated_config(existing, request)

    assert updated is existing


def test_select_updated_config_updates_timestamp_when_only_api_key_field_is_set() -> None:
    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    request = UpdateProviderUseCaseRequest.model_construct(
        provider_id=existing.id,
        api_key=SecretStr("new-key"),
        _fields_set={"api_key"},
    )

    updated = UpdateProviderUseCase._select_updated_config(existing, request)

    assert updated is not existing
    assert existing.updated_at is not None
    assert updated.updated_at is not None
    assert updated.updated_at > existing.updated_at


def test_build_updated_config_allows_explicit_null_model_management_url() -> None:
    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com/v1",
        model_management_url="https://example.com",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    request = UpdateProviderUseCaseRequest(
        provider_id=existing.id,
        model_management_url=None,
    )

    updated = UpdateProviderUseCase._build_updated_config(existing, request)

    assert updated.model_management_url is None


def test_apply_field_updates_skips_none_for_optional_fields() -> None:
    data: dict[str, object] = {"name": "before"}
    request = UpdateProviderUseCaseRequest(provider_id="provider-1", name=None, model_management_url=None)

    UpdateProviderUseCase._apply_field_updates(data, request)

    assert data == {"name": "before", "model_management_url": None}


def test_build_updated_config_wraps_validation_error() -> None:
    invalid_existing = ProviderConfig.model_construct(
        id="provider-1",
        name=None,
        provider_type="openai_compatible",
        base_url="https://example.com",
        timeout_seconds=30,
        model_management_url=None,
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    request = UpdateProviderUseCaseRequest.model_construct(provider_id="provider-1", _fields_set=set())

    with pytest.raises(AppException) as exc_info:
        UpdateProviderUseCase._build_updated_config(invalid_existing, request)

    assert exc_info.value.error_code == ValidationErrorCode.REQUEST_VALIDATION
    assert exc_info.value.context["validation_errors"] == {
        "name": [
            {
                "type": "string_type",
                "message": "Input should be a valid string",
                "location": ["name"],
            }
        ]
    }
