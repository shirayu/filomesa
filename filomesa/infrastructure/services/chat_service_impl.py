"""Concrete implementation of chat service using LLM provider."""

from collections.abc import AsyncGenerator

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_service import ChatServiceInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface, ProviderRequestOptionsCapability
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_model import ProviderModel


class ChatServiceImpl(ChatServiceInterface):
    """Concrete implementation of chat service using LLM provider.

    This service acts as an adapter between the domain ChatServiceInterface
    and the infrastructure LLMProviderInterface.
    """

    def __init__(
        self,
        llm_provider: LLMProviderInterface | ProviderRegistryInterface,
    ) -> None:
        """Initialize with LLM provider.

        Args:
            llm_provider: The LLM provider instance to use for chat operations
        """
        self._llm_provider = llm_provider

    async def _provider_for_model(self, model: str) -> LLMProviderInterface:
        if isinstance(self._llm_provider, ProviderRegistryInterface):
            return await self._llm_provider.resolve_async(ModelIdentifier.parse(model))
        return self._llm_provider

    async def get_available_models(self) -> list[ProviderModel]:
        """Get available models from the provider.

        Returns:
            List of available models

        Raises:
            AppException: If retrieving models fails
        """
        if isinstance(self._llm_provider, ProviderRegistryInterface):
            models: list[ProviderModel] = []
            for provider_id in self._llm_provider.list_provider_ids():
                provider = self._llm_provider.get(provider_id)
                models.extend(await provider.get_available_models())
            return models
        return await self._llm_provider.get_available_models()

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletionResult:
        """Handle non-streaming chat completion.

        Args:
            request: Type-safe chat completion request

        Returns:
            Chat completion response

        Raises:
            AppException: If chat completion fails
        """
        provider = await self._provider_for_model(request.model)
        return await provider.complete_chat(request)

    def stream_chat(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent]:
        """Handle streaming chat completion.

        Args:
            request: Type-safe chat streaming request

        Returns:
            Async generator of streaming completion data

        Raises:
            AppException: If streaming completion fails
        """
        return self._stream_impl(request)

    async def _stream_impl(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent]:
        from filomesa.domain.value_objects.chat_params import ChatParams

        params = request.chat_params or ChatParams(
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            top_p=request.top_p,
            stop=request.stop,
        )

        provider = await self._provider_for_model(request.model)
        if request.provider_request_options is None:
            provider_stream = provider.stream_chat_from_messages(
                messages=request.messages,
                model=request.model,
                params=params,
                model_reference=request.model_reference,
            )
        else:
            if not isinstance(provider, ProviderRequestOptionsCapability):
                raise AppException(
                    ProviderErrorCode.REQUEST_OPTIONS_INVALID, "Provider does not support request options"
                )
            provider_stream = provider.stream_chat_with_request_options(
                request.messages,
                request.model,
                params,
                request.model_reference,
                request.provider_request_options,
            )
        async for chunk in provider_stream:
            yield chunk
