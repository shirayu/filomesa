"""Use case for continuing a persisted assistant message."""

from __future__ import annotations

import logging

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams, apply_reasoning_capability_gate
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.continuation_preparation import prepare_provider_messages
from filomesa.usecase.chat.continuation_streaming import (
    build_replay_response_generator,
    build_response_generator,
)
from filomesa.usecase.chat.continuation_validation import validate_not_structured_output
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ContinueAssistantMessageUseCaseRequest,
    ContinueAssistantMessageUseCaseResponse,
)
from filomesa.usecase.chat.durable_action_heartbeat import UnitOfWorkFactory
from filomesa.usecase.chat.durable_tree_action_admission import admit_tree_stable_action
from filomesa.usecase.chat.provider_resolution import validated_model_identifier
from filomesa.usecase.common.base import BaseUseCase

_UseCaseBase = BaseUseCase[ContinueAssistantMessageUseCaseRequest, ContinueAssistantMessageUseCaseResponse]

logger = logging.getLogger(__name__)


class ContinueAssistantMessageUseCase(_UseCaseBase):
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
    ) -> None:
        self._uow = uow
        self._storage = storage
        self._provider_registry = provider_registry
        self._media_settings = media_settings
        self._abort_persist_timeout_seconds = abort_persist_timeout_seconds
        self._stream_registry = stream_registry
        self._uow_factory = uow_factory
        self._resource_supervisor = resource_supervisor

    async def execute(self, request: ContinueAssistantMessageUseCaseRequest) -> ContinueAssistantMessageUseCaseResponse:
        resolved_identifier = validated_model_identifier(
            await self._provider_registry.resolve_identifier_async(request.model_identifier)
        )
        if resolved_identifier is None:
            model_identifier = request.model_identifier
            provider = await self._provider_registry.resolve_async(model_identifier)
        else:
            model_identifier = resolved_identifier
            provider = self._provider_registry.get(model_identifier.provider_id)
        model_reference = model_identifier.to_wire_value()
        if (
            request.provider_request_patch
            and request.provider_request_patch.provider_request_options is not None
            and not getattr(provider, "supports_provider_request_options", False)
        ):
            raise AppException(
                ProviderErrorCode.REQUEST_OPTIONS_INVALID,
                "The selected provider does not support request options",
            )
        params = apply_reasoning_capability_gate(self._resolve_params(request), request.capabilities)
        patch = request.provider_request_patch
        chat_prompt_config = request.chat_prompt_config
        provider_request_options = patch.provider_request_options if patch else None
        prepared = await prepare_provider_messages(
            uow=self._uow,
            storage=self._storage,
            media_settings=self._media_settings,
            request=request,
            chat_prompt_config=chat_prompt_config,
        )
        validate_not_structured_output(params, prepared.source_message)
        durable_action = None
        if request.action_id is not None and request.request_correlation_id is not None and request.target is not None:
            durable_action = await admit_tree_stable_action(
                uow=self._uow,
                action_id=request.action_id,
                request_correlation_id=request.request_correlation_id,
                session_id=request.session_id,
                user_id=request.user_id,
                expected_revision=request.expected_revision,
                target=request.target,
            )
        control_frame = None
        if request.action_id is not None and request.request_correlation_id is not None:
            control_frame = DurableControlFrame(
                action_id=request.action_id,
                request_correlation_id=request.request_correlation_id,
                assistant_message_id=request.assistant_message_id,
                action_kind=DurableActionKind.CONTINUE,
            )
        if prepared.replay_result is not None:
            return ContinueAssistantMessageUseCaseResponse(
                completion=build_replay_response_generator(prepared.replay_result, control_frame)
            )
        assert prepared.source_message is not None
        return ContinueAssistantMessageUseCaseResponse(
            completion=build_response_generator(
                uow=self._uow,
                provider=provider,
                provider_messages=prepared.provider_messages,
                model_name=model_identifier.provider_model_id,
                model_reference=model_reference,
                params=params,
                request=request,
                source_message=prepared.source_message,
                has_images=prepared.has_images,
                chat_prompt_config=chat_prompt_config,
                provider_request_options=provider_request_options,
                abort_persist_timeout_seconds=self._abort_persist_timeout_seconds,
                logger=logger,
                stream_registry=self._stream_registry,
                durable_action=durable_action,
                uow_factory=self._uow_factory,
                control_frame=control_frame,
                resource_supervisor=self._resource_supervisor,
                context_selection=prepared.context_selection,
            )
        )

    def _resolve_params(self, request: ContinueAssistantMessageUseCaseRequest) -> ChatParams:
        if request.provider_request_patch is None or request.provider_request_patch.params is None:
            return request.params
        patch_values = request.provider_request_patch.params.model_dump(exclude_unset=True)
        return request.params.model_copy(update=patch_values)
