"""Catalog ProviderAppearance chat-parameter signal propagation tests."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest

from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_params import RecommendedChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.chat.list_model_catalog import ListModelCatalogUseCase, ListModelCatalogUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import UnexpectedProviderStreaming
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class _StubProvider(UnexpectedProviderStreaming):
    """Minimal stub provider that returns a fixed model list."""

    def __init__(self, models: list[Any]) -> None:
        self._models = models
        self.supports_model_management = False
        self.supports_litellm_catalog = False

    async def get_available_models(self) -> list[Any]:
        return list(self._models)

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


def _model(model_id: str, meta: dict[str, object]) -> Model:
    model = Model(id=model_id, created=123456, object="model", owned_by="test")
    return model.model_copy(update={"meta": meta})


@pytest.mark.asyncio
async def test_catalog_publishes_typed_chat_parameter_signals_on_provider_appearance() -> None:
    user_id = uuid.uuid4()
    registry = make_provider_registry()
    registry.register(
        "local",
        _StubProvider(
            models=[
                _model(
                    "opaque-model",
                    meta={"llamaswap": {"recommended_temperature": 0.6}},
                )
            ]
        ),
    )

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    appearance = result.catalog.items[0].provider_appearances[0]
    assert appearance.recommended_chat_params == RecommendedChatParams(temperature=0.6)
