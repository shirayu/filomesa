"""Request payload builder for OpenAI-compatible providers."""

import random
from typing import Any

from filomesa.domain.constants import ProviderSeedSettings
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.openai_payload_builder import prepare_openai_api_messages


class RequestPayloadBuilder:
    """Builds API request payloads for OpenAI-compatible providers."""

    REPETITION_PENALTY_WIRE_KEYS = {
        ProviderType.OPENAI_COMPATIBLE: "repetition_penalty",
        ProviderType.LLAMA_SWAP: "repeat_penalty",
        ProviderType.LLAMA_CPP: "repeat_penalty",
    }

    @staticmethod
    def _add_request_options(payload: dict[str, Any], request: ChatCompletionRequest) -> None:
        if request.options:
            payload.update({key: value for key, value in request.options.items() if key != "reasoning_effort"})
        if request.chat_params is None:
            return
        if request.chat_params.reasoning_effort is not None:
            payload["reasoning_effort"] = request.chat_params.reasoning_effort
        if request.chat_params.response_format is not None:
            payload["response_format"] = request.chat_params.response_format

    @staticmethod
    def _add_stream_fields(payload: dict[str, Any], request: ChatCompletionRequest) -> None:
        if isinstance(request, ChatStreamRequest) and request.stream_options:
            payload["stream_options"] = request.stream_options.model_dump(exclude_none=True)
        if request.stream:
            payload["stream"] = True

    @staticmethod
    def build_api_payload(
        request: ChatCompletionRequest,
        provider_type: ProviderType = ProviderType.OPENAI_COMPATIBLE,
    ) -> dict[str, Any]:
        """Convert domain request to provider payload without mutating the value object.

        Args:
            request: Type-safe chat completion request

        Returns:
            API request payload dictionary
        """
        messages = prepare_openai_api_messages(request.messages)

        optional_fields = {
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
            "frequency_penalty": request.frequency_penalty,
            "presence_penalty": request.presence_penalty,
            "stop": request.stop,
        }
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            **{k: v for k, v in optional_fields.items() if v is not None},
        }

        # Handle seed: use provided seed or generate random seed for payload only
        if request.chat_params is not None:
            seed = request.chat_params.seed
            if seed is None:
                # Generate random seed for this request (do not mutate value object)
                seed = random.randint(0, ProviderSeedSettings.MAX_UINT32_SEED)
            payload["seed"] = seed

        RequestPayloadBuilder._add_request_options(payload, request)
        extra_body: dict[str, Any] = {}
        if request.top_k is not None:
            extra_body["top_k"] = request.top_k
        if request.repetition_penalty is not None:
            repetition_key = RequestPayloadBuilder.REPETITION_PENALTY_WIRE_KEYS[provider_type]
            extra_body[repetition_key] = request.repetition_penalty
        if request.provider_request_options is not None:
            chat_template_kwargs = request.provider_request_options.chat_template_kwargs.model_dump(exclude_none=True)
            if chat_template_kwargs:
                extra_body["chat_template_kwargs"] = chat_template_kwargs
        if extra_body:
            payload["extra_body"] = extra_body
        RequestPayloadBuilder._add_stream_fields(payload, request)
        return payload
