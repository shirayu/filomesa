"""Shared provider streaming behavior for test doubles."""

from collections.abc import AsyncGenerator

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.provider_message import ProviderMessage


class ProviderStreamingNotImplemented:
    """Reject unexpected calls to an unused provider streaming capability."""

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: str | WireModelId | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        raise NotImplementedError


class UnexpectedProviderStreaming:
    """Raise an assertion when a test must not stream through its provider."""

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: str | WireModelId | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        raise AssertionError("Unexpected stream_chat_from_messages call")
