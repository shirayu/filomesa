"""Helpers for model annotation copy use case tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import ProviderId, ProviderModelId, WireModelId
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from tests.factories.provider_registry import make_provider_registry

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class StubProvider:
    def __init__(self, models: list[Any] | None = None, error: AppException | None = None) -> None:
        self._models = models or []
        self._error = error

    async def get_available_models(self) -> list[Any]:
        if self._error is not None:
            raise self._error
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

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        return None

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        return None

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: WireModelId | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        raise AssertionError("Unexpected stream_chat_from_messages call")


def registry_with_provider(provider_id: ProviderId, provider: StubProvider) -> ProviderRegistry:
    registry = make_provider_registry()
    registry.register(provider_id, provider)
    return registry
