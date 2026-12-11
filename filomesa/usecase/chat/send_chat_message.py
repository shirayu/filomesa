"""Use case for sending a chat message with media promotions and transactional consistency."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

from pydantic import Field, model_validator

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.background_task_supervisor import BackgroundTaskSupervisorInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams, apply_reasoning_capability_gate
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.durable_action_contract import (
    DurableActionTarget,
    DurableControlFrame,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    DurationSeconds,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
    generate_message_id,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import ModelCapabilities
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.continuation_validation import validate_audio_input_support, validate_vision_support
from filomesa.usecase.chat.durable_action_heartbeat import UnitOfWorkFactory
from filomesa.usecase.chat.durable_send_admission import persist_initial_message_and_admit
from filomesa.usecase.chat.provider_message_conversion import build_provider_messages
from filomesa.usecase.chat.provider_resolution import validated_model_identifier
from filomesa.usecase.chat.send_chat_message_helpers import (
    build_ordered_history,
    ensure_assistant_message_id_not_used_by_another_session,
)
from filomesa.usecase.chat.send_chat_message_persistence import persist_user_message_if_not_exists
from filomesa.usecase.chat.send_chat_message_streaming import build_response_generator
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import validate_text_attachment_limits
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

logger = logging.getLogger(__name__)


class SendChatMessageUseCaseRequest(UseCaseRequest):
    session_id: SessionId
    message: ChatMessage
    user_id: UserId
    model_identifier: ModelIdentifier
    params: ChatParams
    assistant_message_id: MessageId
    expected_revision: SessionRevision
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    provider_request_options: ProviderRequestOptions | None = None
    chat_prompt_config: ChatPromptConfig | None
    action_kind: DurableActionKind = DurableActionKind.SEND
    action_id: ActionId | None = None
    request_correlation_id: RequestCorrelationId | None = None
    target: DurableActionTarget | None = None

    @model_validator(mode="after")
    def validate_durable_target(self) -> SendChatMessageUseCaseRequest:
        durable_fields = (self.action_id, self.request_correlation_id, self.target)
        if any(field is not None for field in durable_fields) and not all(
            field is not None for field in durable_fields
        ):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Durable action fields must be provided together.",
            )
        if self.target is None:
            return self
        if (
            self.action_kind == DurableActionKind.CONTINUE
            or self.target.action_kind != self.action_kind
            or self.target.assistant_message_id != self.assistant_message_id
            or not _target_matches_message(self.target, self.message)
        ):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Durable target does not match the send request.",
            )
        return self


class SendChatMessageUseCaseResponse(UseCaseResponse):
    completion: AsyncGenerator[ChatStreamEvent]


def _target_matches_message(target: DurableActionTarget, message: ChatMessage) -> bool:
    if isinstance(target, SendActionTarget):
        return target.user_message_id == message.id and target.parent_message_id == message.parent_chat_message_id
    if isinstance(target, EditSubmitActionTarget):
        return (
            target.edited_user_message_id == message.id and target.parent_message_id == message.parent_chat_message_id
        )
    if isinstance(target, ResendActionTarget):
        return (
            target.resent_user_message_id == message.id and target.parent_message_id == message.parent_chat_message_id
        )
    if isinstance(target, RegenerateActionTarget):
        return target.parent_user_message_id == message.id
    return False


class SendChatMessageUseCase(BaseUseCase[SendChatMessageUseCaseRequest, SendChatMessageUseCaseResponse]):
    """Use case for sending a chat message with media promotions and streaming."""

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        storage: MediaStorageInterface,
        provider_registry: ProviderRegistryInterface,
        media_settings: MediaSettings,
        abort_persist_timeout_seconds: DurationSeconds,
        stream_registry: ChatStreamRegistryInterface | None = None,
        uow_factory: UnitOfWorkFactory | None = None,
        resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
        background_task_supervisor: BackgroundTaskSupervisorInterface | None = None,
    ) -> None:
        self._uow = uow
        self._storage = storage
        self._provider_registry = provider_registry
        self._media_settings = media_settings
        self._abort_persist_timeout_seconds = abort_persist_timeout_seconds
        self._stream_registry = stream_registry
        self._uow_factory = uow_factory
        self._resource_supervisor = resource_supervisor
        self._background_task_supervisor = background_task_supervisor

    async def _resolve_provider(
        self, model_identifier: ModelIdentifier
    ) -> tuple[ModelIdentifier, LLMProviderInterface]:
        resolved_identifier = validated_model_identifier(
            await self._provider_registry.resolve_identifier_async(model_identifier)
        )
        if resolved_identifier is None:
            return model_identifier, await self._provider_registry.resolve_async(model_identifier)
        return resolved_identifier, self._provider_registry.get(resolved_identifier.provider_id)

    async def execute(self, request: SendChatMessageUseCaseRequest) -> SendChatMessageUseCaseResponse:
        if request.message.role != MessageRole.USER:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Only user messages can be sent for assistant response generation.",
            )

        model_identifier, provider = await self._resolve_provider(request.model_identifier)
        if request.provider_request_options is not None and not getattr(
            provider, "supports_provider_request_options", False
        ):
            raise AppException(
                ProviderErrorCode.REQUEST_OPTIONS_INVALID,
                "The selected provider does not support request options",
            )
        model_reference = model_identifier.to_wire_value()
        params = apply_reasoning_capability_gate(request.params, request.capabilities)

        message_id = request.message.id or generate_message_id()
        has_images = validate_vision_support([request.message], request.capabilities, model_reference)
        validate_audio_input_support([request.message], request.capabilities, model_reference)
        validate_text_attachment_limits(request.message, self._media_settings)

        user_message = request.message.model_copy(
            update={
                "id": message_id,
                "session_id": request.session_id,
                "user_id": request.user_id,
                "created_at": request.message.created_at or datetime.now(UTC),
            }
        )

        durable_action = None
        if request.action_id is not None and request.request_correlation_id is not None and request.target is not None:
            admission = await persist_initial_message_and_admit(
                uow=self._uow,
                user_message=user_message,
                session_id=request.session_id,
                user_id=request.user_id,
                message_id=message_id,
                expected_revision=request.expected_revision,
                action_id=request.action_id,
                request_correlation_id=request.request_correlation_id,
                target=request.target,
            )
            user_message_evidence = admission.evidence
            durable_action = admission.action
        else:
            user_message_evidence = await persist_user_message_if_not_exists(
                uow=self._uow,
                user_message=user_message,
                session_id=request.session_id,
                user_id=request.user_id,
                message_id=message_id,
                expected_revision=request.expected_revision,
            )
        await ensure_assistant_message_id_not_used_by_another_session(
            self._uow,
            session_id=request.session_id,
            user_id=request.user_id,
            assistant_message_id=request.assistant_message_id,
        )

        async with self._uow:
            history = await self._uow.chat_message_list.list_session_messages(
                session_id=request.session_id,
                offset=0,
                limit=None,
                order="asc",
            )

        ordered_history = build_ordered_history(history, message_id)
        history_messages = ordered_history[:-1]
        from filomesa.usecase.chat.prompt_transformation import apply_prompt_config

        provider_input, context_selection = apply_prompt_config(
            history_messages,
            ordered_history[-1:],
            request.chat_prompt_config,
        )
        provider_messages = await build_provider_messages(self._uow, self._storage, provider_input, request.user_id)

        control_frame = None
        if request.action_id is not None and request.request_correlation_id is not None:
            control_frame = DurableControlFrame(
                action_id=request.action_id,
                request_correlation_id=request.request_correlation_id,
                assistant_message_id=request.assistant_message_id,
                action_kind=request.action_kind,
            )
        return SendChatMessageUseCaseResponse(
            completion=build_response_generator(
                uow=self._uow,
                provider=provider,
                ordered_history=provider_messages,
                model_name=model_identifier.provider_model_id,
                model_reference=model_reference,
                params=params,
                provider_request_options=request.provider_request_options,
                context_selection=context_selection,
                chat_prompt_config=request.chat_prompt_config,
                session_id=request.session_id,
                user_id=request.user_id,
                assistant_message_id=request.assistant_message_id,
                parent_message_id=message_id,
                user_message_evidence=user_message_evidence,
                has_images=has_images,
                abort_persist_timeout_seconds=self._abort_persist_timeout_seconds,
                logger=logger,
                stream_registry=self._stream_registry,
                durable_action=durable_action,
                uow_factory=self._uow_factory,
                control_frame=control_frame,
                resource_supervisor=self._resource_supervisor,
                background_task_supervisor=self._background_task_supervisor,
            )
        )
