"""Tests for provider-backed model management use cases.

Unload guard coverage lives in test_unload_model.py, since UnloadModelUseCase
is now coordination-guarded instead of a bare provider call.
"""

from unittest.mock import MagicMock

import pytest
from openai.types import Model

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.chat.load_model import LoadModelUseCase, LoadModelUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.openai import StubLLMProvider, StubOpenAIClient


class UnsupportedStubLLMProvider(StubLLMProvider):
    @property
    def supports_model_management(self) -> bool:
        return False


class RecordingStubLLMProvider(StubLLMProvider):
    def __init__(self, openai_client: StubOpenAIClient) -> None:
        super().__init__(openai_client)
        self.loaded_provider_model_id: ProviderModelId | None = None

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        self.loaded_provider_model_id = provider_model_id


def _registry() -> tuple[ProviderRegistry, RecordingStubLLMProvider]:
    registry = make_provider_registry()
    client = StubOpenAIClient()
    client.models.set_response([Model(id="model-a", created=0, object="model", owned_by="test")])
    provider = RecordingStubLLMProvider(client)
    registry.register("provider-a", provider)
    return registry, provider


@pytest.mark.asyncio
async def test_load_model_routes_to_provider() -> None:
    registry, provider = _registry()

    response = await LoadModelUseCase(registry).execute(
        LoadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
    )

    assert response.success is True
    assert response.model_id == "provider-a/model-a"
    assert provider.loaded_provider_model_id == "model-a"


@pytest.mark.asyncio
async def test_model_management_rejects_unsupported_provider() -> None:
    registry = make_provider_registry()
    client = StubOpenAIClient()
    client.models.set_response([Model(id="model-a", created=0, object="model", owned_by="test")])
    registry.register("provider-a", UnsupportedStubLLMProvider(client))
    with pytest.raises(AppException) as exc_info:
        await LoadModelUseCase(registry).execute(
            LoadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
        )

    assert exc_info.value.error_code is ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED


@pytest.mark.asyncio
async def test_load_model_falls_back_to_registry_resolve_when_identifier_is_not_resolved() -> None:
    _, provider = _registry()
    compatibility_registry = MagicMock(spec=ProviderRegistryInterface)
    compatibility_registry.resolve_identifier_async.return_value = None
    compatibility_registry.resolve_async.return_value = provider

    response = await LoadModelUseCase(compatibility_registry).execute(
        LoadModelUseCaseRequest(model_identifier=ModelIdentifier.parse("provider-a/model-a"))
    )

    assert response.success is True
    assert response.model_id == "provider-a/model-a"
    compatibility_registry.resolve_async.assert_called_once()
