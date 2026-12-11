"""Tests for the coordination-guarded explicit unload use case.

Covers active/no-active lease, provider failure/retry/clear,
and the unload-check-acquire-commit / acquire-in-flight-unload interleavings from
the model-lease runtime contract.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from openai.types import Model

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseProviderFailure, ModelLeaseProviderFailureState
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.chat.unload_model import UnloadModelUseCase, UnloadModelUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.openai import StubLLMProvider, StubOpenAIClient


class UnsupportedStubLLMProvider(StubLLMProvider):
    @property
    def supports_model_management(self) -> bool:
        return False


class RecordingStubLLMProvider(StubLLMProvider):
    def __init__(self, openai_client: StubOpenAIClient, *, fail: bool = False) -> None:
        super().__init__(openai_client)
        self.unloaded_provider_model_id: ProviderModelId | None = None
        self._fail = fail

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        if self._fail:
            raise AppException(ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED, "boom")
        self.unloaded_provider_model_id = provider_model_id


def _registry(provider: StubLLMProvider) -> ProviderRegistry:
    registry = make_provider_registry()
    provider._client.models.set_response([Model(id="model-a", created=0, object="model", owned_by="test")])
    registry.register("provider-a", provider)
    return registry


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
    def __init__(self, events: list[str], *, active: bool) -> None:
        self._events = events
        self._active = active

    async def list_active_model_identifiers(self) -> list[ModelIdentifier]:
        raise NotImplementedError

    async def has_active_lease(self, model_identifier: ModelIdentifier) -> bool:
        self._events.append(f"has-active-lease:{model_identifier.to_wire_value()}")
        return self._active


class _ProviderFailureRepository:
    def __init__(self, events: list[str]) -> None:
        self._events = events
        self.states: dict[str, ModelLeaseProviderFailureState] = {}

    async def set_failure(
        self, *, model_identifier: ModelIdentifier, state: ModelLeaseProviderFailureState
    ) -> ModelLeaseProviderFailure:
        wire = model_identifier.to_wire_value()
        self._events.append(f"set-failure:{wire}:{state.value}")
        self.states[wire] = state
        return ModelLeaseProviderFailure(model_identifier=model_identifier, state=state, updated_at=datetime.now(UTC))

    async def clear_failure(self, model_identifier: ModelIdentifier) -> None:
        wire = model_identifier.to_wire_value()
        self._events.append(f"clear-failure:{wire}")
        self.states.pop(wire, None)

    async def list_failures(self) -> list[ModelLeaseProviderFailure]:
        raise NotImplementedError


class _Uow:
    def __init__(self, *, active: bool, events: list[str]) -> None:
        self.model_lease_scheduler_query = _SchedulerQuery(events, active=active)
        self.model_lease_coordination = _Coordination(events)
        self.model_lease_provider_failure = _ProviderFailureRepository(events)
        self._events = events

    async def __aenter__(self) -> _Uow:
        self._events.append("uow-enter")
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object
    ) -> None:
        self._events.append("uow-exit")

    async def commit(self) -> None:
        self._events.append("commit")


@pytest.mark.asyncio
async def test_unload_rejects_without_provider_call_when_lease_is_active() -> None:
    """runtime-contract.json acquire-before-unload: reject before any provider call."""
    events: list[str] = []
    provider = RecordingStubLLMProvider(StubOpenAIClient())
    uow = _Uow(active=True, events=events)

    response = await UnloadModelUseCase(uow=uow, provider_registry=_registry(provider)).execute(
        UnloadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
    )

    assert response.success is False
    assert response.blocked_by_active_lease is True
    assert provider.unloaded_provider_model_id is None
    assert events == [
        "uow-enter",
        "lock-enter:provider-a/model-a",
        "has-active-lease:provider-a/model-a",
        "commit",
        "lock-exit:provider-a/model-a",
        "uow-exit",
    ]


@pytest.mark.asyncio
async def test_unload_calls_provider_when_no_active_lease_remains() -> None:
    events: list[str] = []
    provider = RecordingStubLLMProvider(StubOpenAIClient())
    uow = _Uow(active=False, events=events)

    response = await UnloadModelUseCase(uow=uow, provider_registry=_registry(provider)).execute(
        UnloadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
    )

    assert response.success is True
    assert response.blocked_by_active_lease is False
    assert provider.unloaded_provider_model_id == "model-a"
    assert events == [
        "uow-enter",
        "lock-enter:provider-a/model-a",
        "has-active-lease:provider-a/model-a",
        "clear-failure:provider-a/model-a",
        "commit",
        "lock-exit:provider-a/model-a",
        "uow-exit",
    ]


@pytest.mark.asyncio
async def test_unload_records_failure_state_and_reraises_on_provider_error() -> None:
    events: list[str] = []
    provider = RecordingStubLLMProvider(StubOpenAIClient(), fail=True)
    uow = _Uow(active=False, events=events)

    with pytest.raises(AppException):
        await UnloadModelUseCase(uow=uow, provider_registry=_registry(provider)).execute(
            UnloadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
        )

    assert uow.model_lease_provider_failure.states["provider-a/model-a"] == (
        ModelLeaseProviderFailureState.UNLOAD_FAILED
    )
    assert "set-failure:provider-a/model-a:unload-failed" in events
    assert "commit" in events


@pytest.mark.asyncio
async def test_unload_rejects_unsupported_provider_without_entering_coordination() -> None:
    events: list[str] = []
    provider = UnsupportedStubLLMProvider(StubOpenAIClient())
    uow = _Uow(active=False, events=events)

    with pytest.raises(AppException) as exc_info:
        await UnloadModelUseCase(uow=uow, provider_registry=_registry(provider)).execute(
            UnloadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
        )

    assert exc_info.value.error_code is ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED
    assert events == []


@pytest.mark.asyncio
async def test_unload_falls_back_to_registry_resolve_when_identifier_is_not_resolved() -> None:
    events: list[str] = []
    provider = RecordingStubLLMProvider(StubOpenAIClient())
    compatibility_registry = MagicMock(spec=ProviderRegistryInterface)
    compatibility_registry.resolve_identifier_async.return_value = None
    compatibility_registry.resolve_async.return_value = provider
    uow = _Uow(active=False, events=events)

    response = await UnloadModelUseCase(uow=uow, provider_registry=compatibility_registry).execute(
        UnloadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
    )

    assert response.success is True
    assert response.model_id == "provider-a/model-a"
    compatibility_registry.resolve_async.assert_called_once()
