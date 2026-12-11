"""Test stubs for the model catalog use case."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from tests.fakes.provider_streaming import UnexpectedProviderStreaming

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

    async def load_model(self, model_id: str) -> None:
        return None

    async def unload_model(self, model_id: str) -> None:
        return None
