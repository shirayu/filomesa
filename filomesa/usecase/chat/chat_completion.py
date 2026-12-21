from collections.abc import AsyncGenerator, Callable, Iterable
from typing import Any, cast

from pydantic import TypeAdapter, ValidationError

from filomesa.domain.errors.codes import ProviderErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.validation import validation_error_context as validation_context
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import (
    ChatCompletionParameters,
    ChatCompletionRequest,
    ChatStreamRequest,
    ProviderRequestMessage,
    StreamOptions,
)
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import UserId, WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.usecase.chat.parameter_parsing import parse_stop_param
from filomesa.usecase.chat.provider_message_conversion import (
    ProviderMediaResolver,
    build_provider_message,
)
from filomesa.usecase.chat.provider_option_parsing import parse_provider_options, parse_provider_request_options
from filomesa.usecase.chat.provider_resolution import validated_model_identifier
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

_MESSAGE_LIST_ADAPTER: TypeAdapter[list[Any]] = TypeAdapter(list[Any])
_FIELD_INVALID = ValidationErrorCode.FIELD_INVALID


class ChatCompletionUseCaseRequest(UseCaseRequest):
    model_identifier: ModelIdentifier
    completion_params: ChatCompletionParameters
    user_id: UserId | None = None


class ChatCompletionUseCaseResponse(UseCaseResponse):
    completion: ChatCompletionResult | AsyncGenerator[ChatStreamEvent]
    is_streaming: bool


class ChatCompletionUseCase(BaseUseCase[ChatCompletionUseCaseRequest, ChatCompletionUseCaseResponse]):
    def __init__(
        self,
        chat_domain_service: ChatDomainService,
        provider_registry: ProviderRegistryInterface | None = None,
        provider_chat_domain_service_factory: Callable[[LLMProviderInterface], ChatDomainService] | None = None,
        uow: UnitOfWorkInterface | None = None,
        storage: MediaStorageInterface | None = None,
    ):
        self._chat_domain_service = chat_domain_service
        self._uow = uow
        self._storage = storage
        self._provider_registry = provider_registry
        self._provider_chat_domain_service_factory = provider_chat_domain_service_factory

    async def execute(self, request: ChatCompletionUseCaseRequest) -> ChatCompletionUseCaseResponse:
        try:
            completion_params = request.completion_params
            raw_params = completion_params.model_dump(exclude_none=True)
            raw_params.pop("model", None)
            is_streaming = self._extract_streaming_flag(raw_params)
            model_identifier = request.model_identifier
            if self._provider_registry is not None:
                resolved_identifier = validated_model_identifier(
                    await self._provider_registry.resolve_identifier_async(model_identifier)
                )
                if resolved_identifier is not None:
                    model_identifier = resolved_identifier
            message_list = await self._build_provider_messages(self._parse_messages(raw_params), request.user_id)
            stop_param = self._parse_stop_param(raw_params)
            tuning_params = self._extract_tuning_params(raw_params)
            stream_options = self._parse_stream_options(raw_params)
            parse_provider_options(raw_params)
            provider_request_options = parse_provider_request_options(raw_params)
            try:
                structured_output_params = ChatParams.model_validate(
                    {"response_format": raw_params.pop("response_format", None)}
                )
            except ValidationError as exc:
                raise AppException(_FIELD_INVALID, str(exc), context=validation_context(exc)) from exc
            chat_params = self._build_chat_params(stop_param, tuning_params, structured_output_params)
            provider_specific_options = self._build_provider_options(raw_params)
            resolved_provider = await self._resolve_provider(model_identifier)
            if provider_request_options is not None and not getattr(
                resolved_provider, "supports_provider_request_options", False
            ):
                raise AppException(
                    ProviderErrorCode.REQUEST_OPTIONS_INVALID,
                    "The selected provider does not support request options",
                )
            chat_domain_service = self._select_chat_domain_service(resolved_provider)
            chat_request = self._build_chat_request(
                is_streaming=is_streaming,
                message_list=message_list,
                model_value=model_identifier.provider_model_id,
                model_reference=model_identifier.to_wire_value(),
                stop_param=stop_param,
                stream_options=stream_options,
                chat_params=chat_params,
                tuning_params=tuning_params,
                provider_options=provider_specific_options,
                provider_request_options=provider_request_options,
            )

            completion = await chat_domain_service.create_chat_completion(chat_request)

            return ChatCompletionUseCaseResponse(completion=completion, is_streaming=is_streaming)
        except ValueError as e:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, str(e)) from e

    async def _build_provider_messages(
        self,
        messages: list[ProviderRequestMessage],
        user_id: UserId | None,
    ) -> list[ProviderMessage]:
        if user_id is None:
            return [
                await build_provider_message(
                    role=message.role,
                    text_content=message.text_content,
                    parts=message.to_domain_parts(),
                    resolver=None,
                )
                for message in messages
            ]
        if self._uow is None or self._storage is None:
            raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "Media asset repository is not configured")
        async with self._uow:
            resolver = ProviderMediaResolver(self._uow, self._storage, user_id)
            return [
                await build_provider_message(
                    role=message.role,
                    text_content=message.text_content,
                    parts=message.to_domain_parts(),
                    resolver=resolver,
                )
                for message in messages
            ]

    def _select_chat_domain_service(self, provider: LLMProviderInterface | None) -> ChatDomainService:
        if provider is None:
            return self._chat_domain_service
        if self._provider_chat_domain_service_factory is None:
            return self._chat_domain_service
        return self._provider_chat_domain_service_factory(provider)

    async def _resolve_provider(self, model_identifier: ModelIdentifier) -> LLMProviderInterface | None:
        if self._provider_registry is None:
            return None
        return await self._provider_registry.resolve_async(model_identifier)

    def _extract_streaming_flag(self, raw_params: dict[str, Any]) -> bool:
        return bool(raw_params.pop("stream", False))

    def _parse_messages(self, raw_params: dict[str, Any]) -> list[ProviderRequestMessage]:
        raw_messages = raw_params.pop("messages", [])
        iterable_messages: list[Any]
        if raw_messages is None:
            iterable_messages = []
        elif isinstance(raw_messages, list):
            iterable_messages = _MESSAGE_LIST_ADAPTER.validate_python(raw_messages)
        elif isinstance(raw_messages, Iterable) and not isinstance(raw_messages, (str, bytes)):
            iterable_messages = list(raw_messages)  # pyright: ignore[reportUnknownArgumentType]  # convert arbitrary iterables to list
        else:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Messages must be provided as a list, got: {type(raw_messages).__name__}",
            )

        message_list: list[ProviderRequestMessage] = []
        for msg_item in iterable_messages:
            if isinstance(msg_item, ProviderRequestMessage):
                message_list.append(msg_item)
            elif isinstance(msg_item, dict):
                try:
                    message_list.append(ProviderRequestMessage.model_validate(msg_item))
                except ValidationError as exc:
                    raise AppException(_FIELD_INVALID, str(exc), context=validation_context(exc)) from exc
            else:
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    f"Unsupported message payload type: {type(msg_item).__name__}",
                )
        return message_list

    def _parse_stop_param(self, raw_params: dict[str, Any]) -> str | list[str] | None:
        return parse_stop_param(raw_params)

    def _extract_tuning_params(self, raw_params: dict[str, Any]) -> dict[str, Any]:
        temperature = cast(float | None, raw_params.pop("temperature", None))
        max_completion_tokens = cast(int | None, raw_params.pop("max_completion_tokens", None))
        max_tokens = cast(int | None, raw_params.pop("max_tokens", None))
        effective_max_tokens = max_completion_tokens if max_completion_tokens is not None else max_tokens
        return {
            "temperature": temperature,
            "effective_max_tokens": effective_max_tokens,
            "max_completion_tokens": max_completion_tokens,
            "max_tokens": max_tokens,
            "top_p": cast(float | None, raw_params.pop("top_p", None)),
            "top_k": cast(int | None, raw_params.pop("top_k", None)),
            "repetition_penalty": cast(float | None, raw_params.pop("repetition_penalty", None)),
            "frequency_penalty": cast(float | None, raw_params.pop("frequency_penalty", None)),
            "presence_penalty": cast(float | None, raw_params.pop("presence_penalty", None)),
            "seed": cast(int | None, raw_params.pop("seed", None)),
            "reasoning_effort": raw_params.pop("reasoning_effort", None),
        }

    def _parse_stream_options(self, raw_params: dict[str, Any]) -> StreamOptions | None:
        stream_options_input = raw_params.pop("stream_options", None)
        if stream_options_input is None:
            return None
        if isinstance(stream_options_input, StreamOptions):
            return stream_options_input
        if isinstance(stream_options_input, dict):
            try:
                return StreamOptions.model_validate(stream_options_input)
            except ValidationError as exc:
                raise AppException(_FIELD_INVALID, str(exc), context=validation_context(exc)) from exc
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Unsupported stream_options payload type: {type(stream_options_input).__name__}",
        )

    def _build_chat_params(
        self,
        stop_param: str | list[str] | None,
        tuning_params: dict[str, Any],
        structured_output_params: ChatParams,
    ) -> ChatParams:
        return ChatParams(
            temperature=tuning_params["temperature"],
            max_completion_tokens=tuning_params["max_completion_tokens"],
            max_tokens=tuning_params["max_tokens"],
            top_p=tuning_params["top_p"],
            top_k=tuning_params["top_k"],
            repetition_penalty=tuning_params["repetition_penalty"],
            frequency_penalty=tuning_params["frequency_penalty"],
            presence_penalty=tuning_params["presence_penalty"],
            seed=tuning_params["seed"],
            reasoning_effort=tuning_params["reasoning_effort"],
            response_format=structured_output_params.response_format,
            stop=stop_param,
        )

    def _build_provider_options(self, raw_params: dict[str, Any]) -> dict[str, Any]:
        raw_params.pop("chat_prompt_config", None)
        return {key: value for key, value in raw_params.items() if value is not None}

    def _build_chat_request(
        self,
        is_streaming: bool,
        message_list: list[ProviderMessage],
        model_value: str,
        model_reference: WireModelId,
        stop_param: str | list[str] | None,
        stream_options: StreamOptions | None,
        chat_params: ChatParams,
        tuning_params: dict[str, Any],
        provider_options: dict[str, Any],
        provider_request_options: ProviderRequestOptions | None,
    ) -> ChatStreamRequest | ChatCompletionRequest:
        if is_streaming:
            stream_opts = stream_options or StreamOptions(include_usage=True)
            return ChatStreamRequest(
                messages=message_list,
                model=model_value,
                model_reference=model_reference,
                temperature=tuning_params["temperature"],
                max_tokens=tuning_params["effective_max_tokens"],
                top_p=tuning_params["top_p"],
                top_k=tuning_params["top_k"],
                repetition_penalty=tuning_params["repetition_penalty"],
                frequency_penalty=tuning_params["frequency_penalty"],
                presence_penalty=tuning_params["presence_penalty"],
                stop=stop_param,
                stream_options=stream_opts,
                options=provider_options,
                provider_request_options=provider_request_options,
                chat_params=chat_params,
            )

        return ChatCompletionRequest(
            messages=message_list,
            model=model_value,
            model_reference=model_reference,
            stream=False,
            temperature=tuning_params["temperature"],
            max_tokens=tuning_params["effective_max_tokens"],
            top_p=tuning_params["top_p"],
            top_k=tuning_params["top_k"],
            repetition_penalty=tuning_params["repetition_penalty"],
            frequency_penalty=tuning_params["frequency_penalty"],
            presence_penalty=tuning_params["presence_penalty"],
            stop=stop_param,
            options=provider_options,
            provider_request_options=provider_request_options,
            chat_params=chat_params,
        )
