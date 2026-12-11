"""Provider-message preparation for assistant continuation."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.decision_series_policy import ensure_no_decision_content
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.generation_record import GenerationContextSelection
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.continuation_provider_messages import (
    apply_provider_request_patch,
    build_ordered_history,
    build_prefix_message,
)
from filomesa.usecase.chat.continuation_validation import (
    validate_assistant_message_id_available,
    validate_audio_input_support,
    validate_source_message,
    validate_vision_support,
)
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.prompt_transformation import apply_prompt_config
from filomesa.usecase.chat.provider_message_conversion import build_provider_messages, exclude_decision_messages
from filomesa.usecase.common.chat import get_session_for_user, validate_text_attachment_limits
from filomesa.usecase.common.chat_message_identity import ensure_deleted_source_continuation_identity
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedContinuationMessageResult,
    PersistedMutationExecutionContext,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from filomesa.usecase.common.persisted_mutation_retry_execution import (
    precheck_retry_noop_message_mutation,
    verify_retry_noop_message_replay,
)

CONTINUATION_EXECUTION = PersistedMutationExecutionContext(
    mutation_id=PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE,
    caller_kind=PersistedMutationCallerKind.CHAT_STREAM_CONTINUE_API,
    persisted_step_kind=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
    evidence_source=PersistedMutationRevisionBatonSource.STREAM_METADATA,
)


class PreparedContinuationMessages(BaseModel):
    """Provider input or an already-persisted replay for a continuation request."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    source_message: ChatMessage | None
    provider_messages: list[ProviderMessage]
    has_images: bool
    replay_result: PersistedContinuationMessageResult | None = None
    context_selection: GenerationContextSelection | None = None


async def prepare_provider_messages(
    *,
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    media_settings: MediaSettings,
    request: ContinueAssistantMessageUseCaseRequest,
    chat_prompt_config: ChatPromptConfig | None,
) -> PreparedContinuationMessages:
    async with uow:
        session = await get_session_for_user(uow.chat_session_query, request.session_id, request.user_id)
        existing_assistant_message = await validate_assistant_message_id_available(
            uow,
            request,
            allow_existing_in_session=True,
        )
        precheck_retry_noop_message_mutation(
            CONTINUATION_EXECUTION,
            session=session,
            expected_revision=request.expected_revision,
            existing_message=existing_assistant_message is not None,
        )
        source_message = await uow.chat_message_by_id_query.get_message_in_session(
            request.session_id,
            request.source_message_id,
        )
        can_replay_deleted_source = (
            source_message is None and existing_assistant_message is not None and request.delete_source_after_continue
        )
        if can_replay_deleted_source:
            assert existing_assistant_message is not None

            def ensure_payload_identity(existing: ChatMessage, candidate: ChatMessage) -> ChatMessage:
                del candidate
                return ensure_deleted_source_continuation_identity(
                    existing,
                    session_id=request.session_id,
                    user_id=request.user_id,
                    message_id=request.assistant_message_id,
                    deleted_source_message_id=request.source_message_id,
                    edited_content=request.edited_content,
                    mismatch_message="assistant_message_id is already used in this session.",
                )

            retry = verify_retry_noop_message_replay(
                CONTINUATION_EXECUTION,
                session=session,
                expected_revision=request.expected_revision,
                existing_message=existing_assistant_message,
                candidate_message=existing_assistant_message,
                message_id=request.assistant_message_id,
                payload_identity_provider=ensure_payload_identity,
                deleted_source_message_id=request.source_message_id,
            )
            return PreparedContinuationMessages(
                source_message=None,
                provider_messages=[],
                has_images=False,
                replay_result=PersistedContinuationMessageResult(
                    message=retry.message,
                    deleted_source_message_id=retry.message.deleted_source_message_id,
                    session_revision=retry.session_revision,
                    evidence=retry.evidence,
                ),
            )
        validate_source_message(source_message, request)
        history = await uow.chat_message_list.list_session_messages(
            request.session_id,
            offset=0,
            limit=None,
            order="asc",
        )
        ensure_no_decision_content(history)

    assert source_message is not None
    ordered_history = exclude_decision_messages(build_ordered_history(history, source_message.parent_chat_message_id))
    prefix_message = build_prefix_message(source_message, request)
    validate_text_attachment_limits(prefix_message, media_settings)
    constructed_messages, context_selection = apply_prompt_config(
        ordered_history,
        [prefix_message],
        chat_prompt_config,
        include_before_assistant=False,
        preserve_trailing_user=True,
    )
    has_images = validate_vision_support(
        constructed_messages, request.capabilities, request.model_identifier.to_wire_value()
    )
    validate_audio_input_support(constructed_messages, request.capabilities, request.model_identifier.to_wire_value())
    constructed_messages = apply_provider_request_patch(
        constructed_messages=constructed_messages,
        patch=request.provider_request_patch,
    )
    if (
        request.provider_request_patch is not None
        and request.provider_request_patch.request_messages_mode.value == "replace"
    ):
        context_selection = GenerationContextSelection(message_ids=[], selected_message_count=0)
    provider_messages = await build_provider_messages(uow, storage, constructed_messages, request.user_id)
    return PreparedContinuationMessages(
        source_message=source_message,
        provider_messages=provider_messages,
        has_images=has_images,
        context_selection=context_selection,
    )
