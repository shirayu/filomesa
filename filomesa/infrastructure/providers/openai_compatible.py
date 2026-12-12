"""OpenAI-compatible LLM provider implementation.

This provider supports OpenAI-compatible APIs including:
- OpenAI API (https://api.openai.com)
- llama-swap (local OpenAI-compatible server)
- Other OpenAI-compatible endpoints
"""

from collections.abc import AsyncGenerator

import httpx2
from openai import APITimeoutError, AsyncOpenAI
from openai.types.chat import ChatCompletion
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.errors.codes import ProviderErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderModelId, WireModelId
from filomesa.domain.value_objects.llama_swap_config import LlamaSwapConfigReadback
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapCompatibility
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_draft_model_test import ProviderDraftModelTestResult
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_performance import ProviderPerformanceStats
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderRequest, SystemOneProviderResponse
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.providers.chat_completion_normalizer import normalize_chat_completion
from filomesa.infrastructure.providers.error_handler import OpenAIErrorHandler
from filomesa.infrastructure.providers.model_manager import ModelManager
from filomesa.infrastructure.providers.request_builder import RequestPayloadBuilder
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.infrastructure.providers.system_one import build_system_one_payload, decode_system_one_response

logger = get_logger(__name__)


class OpenAICompatibleProvider(LLMProviderInterface):
    """OpenAI-compatible LLM provider.

    This provider uses the OpenAI SDK to communicate with OpenAI-compatible APIs.
    It also supports model management features for llama-swap or similar services.
    """

    def __init__(
        self,
        openai_client: AsyncOpenAI,
        storage: MediaStorageInterface | None,
        model_management_url: str | None = None,
        httpx_client: httpx2.AsyncClient | None = None,
        stream_first_token_timeout_seconds: DurationSeconds = (
            SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
        ),
        stream_inter_chunk_timeout_seconds: DurationSeconds = (
            SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT
        ),
        stream_model_load_timeout_seconds: DurationSeconds = (
            SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
        ),
        supports_performance_stats: bool = False,
        supports_llama_swap_config_readback: bool = False,
        api_key: str | None = None,
        supports_litellm_catalog: bool = False,
        provider_type: ProviderType = ProviderType.OPENAI_COMPATIBLE,
    ) -> None:
        self._openai_client = openai_client
        self._model_manager = ModelManager(
            model_management_url,
            httpx_client,
            supports_performance_stats=supports_performance_stats,
            supports_llama_swap_config_readback=supports_llama_swap_config_readback,
            api_key=api_key,
        )
        self._supports_litellm_catalog = supports_litellm_catalog
        self._provider_type = provider_type
        self._streaming_handler = StreamingChatHandler(
            openai_client,
            first_token_timeout=stream_first_token_timeout_seconds,
            inter_chunk_timeout=stream_inter_chunk_timeout_seconds,
            stream_model_load_timeout_seconds=stream_model_load_timeout_seconds,
            model_state_reader=self._model_manager,
            inference_pause_reader=self._model_manager,
            provider_type=provider_type,
        )
        self._error_handler = OpenAIErrorHandler()
        self._request_builder = RequestPayloadBuilder()
        self._storage = storage

    async def get_available_models(self) -> list[ProviderModel]:
        """Get available models from OpenAI-compatible API.

        Returns:
            List of available models

        Raises:
            AppException: If retrieving models fails
        """
        try:
            logger.debug("Fetching available models from OpenAI-compatible API")
            # Model discovery is best-effort and the caller already exposes a
            # provider-specific partial error. Retrying a dead provider here
            # delays every other provider's model list and competes with live
            # chat streams on the shared event loop. Chat completion retries
            # remain owned by the primary client.
            models_client = self._openai_client.with_options(max_retries=0)
            models_list = await models_client.models.list()
            logger.debug(f"Retrieved {len(models_list.data)} models")
            return [ProviderModel.model_validate(model.model_dump()) for model in models_list.data]
        except Exception as e:
            self._error_handler.handle_api_error(e, "list models")

    async def get_draft_model_test_result(self) -> ProviderDraftModelTestResult:
        """Fetch a safe model-id-only result for an unsaved provider draft."""
        try:
            models_client = self._openai_client.with_options(max_retries=0)
            models_list = await models_client.models.list()
            model_ids = TypeAdapter(list[ProviderModelId]).validate_python([model.id for model in models_list.data])
            return ProviderDraftModelTestResult(models=model_ids, warnings=[])
        except APITimeoutError:
            raise AppException(ProviderErrorCode.DRAFT_TEST_TIMEOUT, "Provider draft model test timed out") from None
        except ValidationError, AttributeError, TypeError, ValueError:
            raise AppException(
                ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE,
                "Provider draft model response was malformed",
            ) from None
        except Exception:
            raise AppException(
                ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE,
                "Provider draft model upstream is unavailable",
            ) from None

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletionResult:
        """Handle non-streaming chat completion.

        Args:
            request: Type-safe chat completion request

        Returns:
            Chat completion response

        Raises:
            AppException: If chat completion fails
        """
        api_request: dict[str, object] | None = None
        try:
            logger.debug(f"Chat completion: model={request.model}, stream={request.stream}")

            api_request = self._request_builder.build_api_payload(request, self._provider_type)
            response: object = await self._openai_client.chat.completions.create(**api_request)  # pyright: ignore[reportUnknownVariableType, reportCallIssue, reportArgumentType]  # Unpacking dict params
            if not isinstance(response, ChatCompletion):
                raise AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "OpenAI completion endpoint returned a stream for a non-streaming request",
                )

            logger.debug(f"Chat completion successful for model: {request.model}")
            normalized = normalize_chat_completion(response)
            return ChatCompletionResult.model_validate(normalized.model_dump())

        except Exception as e:
            self._error_handler.handle_api_error(
                e,
                "complete chat",
                request_payload=api_request,
                inference_paused=self._model_manager.is_model_paused(request.model),
            )

    async def complete_system_one(self, request: SystemOneProviderRequest) -> SystemOneProviderResponse:
        """Call the upstream ``/systemone`` route; only decision-capable upstreams serve it."""
        try:
            payload = build_system_one_payload(request)
            raw: object = await self._openai_client.post("/systemone", cast_to=object, body=payload)
        except Exception as e:
            self._error_handler.handle_api_error(e, "complete System One request")
        return decode_system_one_response(raw)

    def stream_chat_from_messages(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: WireModelId | None = None,
        provider_request_options: ProviderRequestOptions | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        return self.stream_chat_with_request_options(messages, model, params, model_reference, provider_request_options)

    def stream_chat_with_request_options(
        self,
        messages: list[ProviderMessage],
        model: str,
        params: ChatParams,
        model_reference: WireModelId | None,
        provider_request_options: ProviderRequestOptions | None = None,
    ) -> AsyncGenerator[ChatStreamEvent]:
        """Handle streaming chat completion from provider-bound messages.

        Args:
            messages: Provider-bound messages (media already resolved to bytes)
            model: Model identifier
            params: Tuning parameters
        Returns:
            Async generator of streaming completion data

        Raises:
            AppException: If streaming completion fails
        """

        async def _stream() -> AsyncGenerator[ChatStreamEvent]:
            effective_max_tokens = (
                params.max_completion_tokens if params.max_completion_tokens is not None else params.max_tokens
            )
            stream_request = ChatStreamRequest(
                model=model,
                model_reference=model_reference,
                messages=messages,
                temperature=params.temperature,
                max_tokens=effective_max_tokens,
                top_p=params.top_p,
                top_k=getattr(params, "top_k", None),
                repetition_penalty=params.repetition_penalty,
                frequency_penalty=params.frequency_penalty,
                presence_penalty=params.presence_penalty,
                stop=params.stop,
                chat_params=params,
                provider_request_options=provider_request_options,
            )

            api_payload = self._request_builder.build_api_payload(stream_request, self._provider_type)
            async for chunk in self._streaming_handler.stream_chat(stream_request, api_payload):
                yield chunk

        return _stream()

    @property
    def supports_provider_request_options(self) -> bool:
        """This adapter forwards the closed request options through the SDK extra_body wrapper."""
        return True

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        """Stream ready and starting model snapshots from the upstream SSE endpoint."""
        return self._model_manager.stream_model_status()

    @property
    def supports_model_management(self) -> bool:
        """Return whether a model-management endpoint is configured."""
        return self._model_manager.supports_model_management

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        """Load a provider-local model for inference.

        Args:
            provider_model_id: The provider-local model ID to load

        Raises:
            AppException: If the model fails to load

        Note:
            If model management URL is not configured, this is a no-op.
        """
        await self._model_manager.load_model(provider_model_id)

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        """Unload a provider-local model from inference.

        Args:
            provider_model_id: The provider-local model ID to unload

        Raises:
            AppException: If the model fails to unload

        Note:
            If model management URL is not configured, this is a no-op.
        """
        await self._model_manager.unload_model(provider_model_id)

    @property
    def supports_performance_stats(self) -> bool:
        """Return whether this provider instance can report performance stats."""
        return self._model_manager.supports_performance_stats

    async def get_performance_stats(self) -> ProviderPerformanceStats | None:
        """Return the current performance sample, or None if unavailable."""
        return await self._model_manager.get_performance_stats()

    @property
    def supports_llama_swap_config_readback(self) -> bool:
        """Return whether this provider can query llama-swap configuration."""
        return self._model_manager.supports_llama_swap_config_readback

    async def get_llama_swap_config(self) -> LlamaSwapConfigReadback:
        """Return the narrow llama-swap cold-start configuration snapshot."""
        return await self._model_manager.get_llama_swap_config()

    @property
    def supports_llama_swap_compatibility(self) -> bool:
        """Return whether this provider instance is a llama-swap upstream."""
        return self._model_manager.is_llama_swap

    async def get_llama_swap_compatibility(self) -> LlamaSwapCompatibility:
        """Return the upstream version eligibility without raising for expected failures."""
        return await self._model_manager.get_llama_swap_compatibility()

    @property
    def supports_litellm_catalog(self) -> bool:
        """Return whether this provider instance is eligible for LiteLLM catalog matching."""
        return self._supports_litellm_catalog
