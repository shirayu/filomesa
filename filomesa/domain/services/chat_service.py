"""Chat domain service interface."""

from collections.abc import AsyncGenerator
from typing import Protocol, runtime_checkable

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.provider_model import ProviderModel


@runtime_checkable
class ChatServiceInterface(Protocol):
    async def get_available_models(self) -> list[ProviderModel]:
        """Get available models from the provider.

        Returns:
            List of available models

        Raises:
            AppException: If retrieving models fails
        """
        ...  # pragma: no cover

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletionResult:
        """Handle non-streaming chat completion.

        Args:
            request: Type-safe chat completion request

        Returns:
            Chat completion response

        Raises:
            AppException: If chat completion fails
        """
        ...  # pragma: no cover

    def stream_chat(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent]:
        """Handle streaming chat completion.

        Args:
            request: Type-safe chat streaming request

        Returns:
            Async generator of streaming completion data

        Raises:
            AppException: If streaming completion fails
        """
        ...  # pragma: no cover


class ChatDomainService:
    def __init__(self, chat_service: ChatServiceInterface):
        """Initialize with chat service implementation."""
        self._chat_service = chat_service

    async def get_available_models(self) -> list[ProviderModel]:
        """Get available models with business rules applied.

        Returns:
            List of available models

        """
        models = await self._chat_service.get_available_models()
        return models

    async def create_chat_completion(
        self,
        request: ChatCompletionRequest | ChatStreamRequest,
    ) -> ChatCompletionResult | AsyncGenerator[ChatStreamEvent]:
        """Create chat completion with business rules validation.

        Args:
            request: Type-safe chat request (completion or streaming)

        Returns:
            Chat completion or streaming generator

        Raises:
            AppException: If business rules are violated
        """
        self._validate_request(request)

        # Route to appropriate service method based on request type
        if isinstance(request, ChatStreamRequest):
            return self._chat_service.stream_chat(request)
        else:
            return await self._chat_service.complete_chat(request)

    def _validate_request(self, request: ChatCompletionRequest | ChatStreamRequest) -> None:

        if not request.messages:
            raise AppException(ValidationErrorCode.FIELD_REQUIRED, "Chat messages cannot be empty")

        if not request.model or not request.model.strip():
            raise AppException(ValidationErrorCode.FIELD_REQUIRED, "Chat model is required")
