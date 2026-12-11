"""Tests for ChatCompletionUseCase with provider registry."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import (
    ChatCompletionParameters,
    ChatCompletionRequest,
    ChatStreamRequest,
)
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from filomesa.usecase.chat.chat_completion import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import UnexpectedProviderStreaming
from tests.unit.stubs.domain_services import StubChatService

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class RecordingProvider(UnexpectedProviderStreaming):
    """Provider that records the last chat request."""

    def __init__(self, completion: ChatCompletion) -> None:
        self._completion = completion
        self.last_request: ChatCompletionRequest | None = None

    async def get_available_models(self) -> list[Model]:
        return [Model(id="gpt-4o", created=0, object="model", owned_by="test")]

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        self.last_request = request
        return self._completion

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


def _provider_service_factory(provider: Any) -> ChatDomainService:
    return ChatDomainService(ChatServiceImpl(provider))


@pytest.fixture
def sample_completion() -> ChatCompletion:
    return ChatCompletion(
        id="chatcmpl-123",
        choices=[{"finish_reason": "stop", "index": 0, "message": {"content": "ok", "role": "assistant"}}],
        created=1677652288,
        model="gpt-4o",
        object="chat.completion",
    )


@pytest.mark.asyncio
async def test_chat_completion_with_provider_registry_strips_provider_prefix(
    chat_domain_service: ChatDomainService,
    sample_completion: ChatCompletion,
) -> None:
    registry = make_provider_registry()
    provider = RecordingProvider(sample_completion)
    registry.register("openai", provider)

    usecase = ChatCompletionUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        provider_chat_domain_service_factory=_provider_service_factory,
    )
    request = ChatCompletionUseCaseRequest(
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        completion_params=ChatCompletionParameters.model_validate(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "stream": False,
            }
        ),
    )

    response = await usecase.execute(request)

    assert response.is_streaming is False
    assert provider.last_request is not None
    assert provider.last_request.model == "gpt-4o"


@pytest.mark.asyncio
async def test_chat_completion_defaults_to_default_provider(
    chat_domain_service: ChatDomainService,
    sample_completion: ChatCompletion,
) -> None:
    registry = make_provider_registry()
    provider = RecordingProvider(sample_completion)
    registry.register("openai", provider)

    usecase = ChatCompletionUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        provider_chat_domain_service_factory=_provider_service_factory,
    )
    request = ChatCompletionUseCaseRequest(
        model_identifier=ModelIdentifier.parse("gpt-4o"),
        completion_params=ChatCompletionParameters.model_validate(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "stream": False,
            }
        ),
    )

    response = await usecase.execute(request)

    assert response.is_streaming is False
    assert provider.last_request is not None
    assert provider.last_request.model == "gpt-4o"


@pytest.mark.asyncio
async def test_chat_completion_rejects_unknown_qualified_provider(
    chat_domain_service: ChatDomainService,
    sample_completion: ChatCompletion,
) -> None:
    registry = make_provider_registry()
    provider = RecordingProvider(sample_completion)
    registry.register("openai", provider)

    usecase = ChatCompletionUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        provider_chat_domain_service_factory=_provider_service_factory,
    )
    request = ChatCompletionUseCaseRequest(
        model_identifier=ModelIdentifier.parse("missing/gpt-4o"),
        completion_params=ChatCompletionParameters.model_validate(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "stream": False,
            }
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    assert exc_info.value.error_code is ProviderErrorCode.PROVIDER_NOT_FOUND


@pytest.mark.asyncio
async def test_chat_completion_rejects_request_options_for_unsupported_provider(
    chat_domain_service: ChatDomainService,
    sample_completion: ChatCompletion,
) -> None:
    registry = make_provider_registry()
    registry.register("openai", RecordingProvider(sample_completion))
    usecase = ChatCompletionUseCase(chat_domain_service=chat_domain_service, provider_registry=registry)
    request = ChatCompletionUseCaseRequest(
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        completion_params=ChatCompletionParameters.model_validate(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "provider_request_options": {"chat_template_kwargs": {"target_lang": "en"}},
            }
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    assert exc_info.value.error_code is ProviderErrorCode.REQUEST_OPTIONS_INVALID


@pytest.mark.asyncio
async def test_chat_completion_falls_back_to_default_service_when_factory_is_none(
    chat_domain_service: ChatDomainService,
    chat_service_stub: StubChatService,
    sample_completion: ChatCompletion,
) -> None:
    """When a provider is resolved but no factory is provided, fall back to the default ChatDomainService."""
    registry = make_provider_registry()
    registry.register("openai", RecordingProvider(sample_completion))

    # No provider_chat_domain_service_factory — covers chat_completion.py line 86
    usecase = ChatCompletionUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        provider_chat_domain_service_factory=None,
    )
    chat_service_stub.set_completion_response(sample_completion)
    request = ChatCompletionUseCaseRequest(
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        completion_params=ChatCompletionParameters.model_validate(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "stream": False,
            }
        ),
    )

    response = await usecase.execute(request)

    assert response.is_streaming is False


@pytest.mark.asyncio
async def test_chat_completion_disallows_fallbacks_when_disabled(
    chat_domain_service: ChatDomainService,
    sample_completion: ChatCompletion,
) -> None:
    registry = make_provider_registry()
    registry.register("openai", RecordingProvider(sample_completion))

    usecase = ChatCompletionUseCase(chat_domain_service=chat_domain_service, provider_registry=registry)
    request = ChatCompletionUseCaseRequest.model_construct(
        model_identifier=ModelIdentifier.parse("missing/gpt-4o"),
        completion_params=ChatCompletionParameters.model_validate(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "stream": False,
                "provider_options": {"allow_fallbacks": False},
            }
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND
