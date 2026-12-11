"""Atomic initial message persistence and durable action admission."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_contract import (
    ACTION_EFFECT_BY_KIND,
    DurableActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionCorrelation,
    DurableActionRecord,
    DurableFallbackSelection,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.usecase.chat.durable_action_admission import admit_durable_action
from filomesa.usecase.common.chat import get_existing_message_by_id, get_session_for_user
from filomesa.usecase.common.chat_message_identity import ensure_same_persisted_message_payload
from filomesa.usecase.common.decision_series import ensure_normal_chat_generation_allowed
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionContext,
    PersistedMutationExecutionEvidence,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from filomesa.usecase.common.persisted_mutation_retry_execution import (
    execute_retry_noop_message_mutation,
)
from filomesa.usecase.common.session_revision import classify_session_revision_miss


class DurableSendAdmissionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    evidence: PersistedMutationExecutionEvidence
    action: DurableActionRecord


async def persist_initial_message_and_admit(
    *,
    uow: UnitOfWorkInterface,
    user_message: ChatMessage,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
    expected_revision: SessionRevision,
    action_id: ActionId,
    request_correlation_id: RequestCorrelationId,
    target: DurableActionTarget,
) -> DurableSendAdmissionResult:
    async with uow:
        session = await get_session_for_user(uow.chat_session_query, session_id, user_id)
        existing_message = await get_existing_message_by_id(uow, user_message, session_id)
        await ensure_normal_chat_generation_allowed(uow, session_id, [user_message])

        async def persist_message() -> ChatMessage:
            return await uow.chat_message_command.add_session_message(session_id, user_message)

        mutation = await execute_retry_noop_message_mutation(
            PersistedMutationExecutionContext(
                mutation_id=PersistedMutationId.SEND_USER_MESSAGE,
                caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
                persisted_step_kind=PersistedMutationStepKind.USER_MESSAGE_PERSIST,
                evidence_source=PersistedMutationRevisionBatonSource.EXISTING_SESSION_RETRY,
            ),
            uow=uow,
            session=session,
            expected_revision=expected_revision,
            existing_message=existing_message,
            candidate_message=user_message,
            message_id=message_id,
            payload_identity_provider=lambda existing, candidate: ensure_same_persisted_message_payload(
                existing,
                candidate,
                session_id=session_id,
                user_id=user_id,
                message_id=message_id,
                mismatch_message="message_id is already used for a different user message.",
            ),
            command=persist_message,
        )
        fallback = await _resolve_fallback(
            uow=uow,
            request_correlation_id=request_correlation_id,
            session_id=session_id,
            user_id=user_id,
            target=target,
            message_id=message_id,
        )
        base_revision = expected_revision
        opened_revision = mutation.session_revision
        if (
            ACTION_EFFECT_BY_KIND[target.action_kind] == SettlementEffect.HISTORY_BLOCKING
            and mutation.evidence.replayed
        ):
            base_revision = mutation.session_revision
            bumped = await uow.chat_session_command.bump_session_revision_for_user(
                user_id,
                session_id,
                base_revision,
            )
            if bumped is None:
                await classify_session_revision_miss(
                    uow,
                    session_id=session_id,
                    user_id=user_id,
                    expected_revision=base_revision,
                )
            opened_revision = bumped.revision
        admission = await admit_durable_action(
            uow=uow,
            action_id=action_id,
            request_correlation_id=request_correlation_id,
            session_id=session_id,
            user_id=user_id,
            target=target,
            base_revision=base_revision,
            opened_revision=opened_revision,
            fallback_selection_kind=fallback.kind,
            fallback_message_id=fallback.message_id,
        )
        if not admission.claim_won:
            raise AppException(
                ChatErrorCode.SESSION_REVISION_CONFLICT,
                "Durable action is already active or terminal",
            )
        await uow.commit()
        return DurableSendAdmissionResult(
            evidence=mutation.evidence,
            action=admission.action,
        )


async def _resolve_fallback(
    *,
    uow: UnitOfWorkInterface,
    request_correlation_id: RequestCorrelationId,
    session_id: SessionId,
    user_id: UserId,
    target: DurableActionTarget,
    message_id: MessageId,
) -> DurableFallbackSelection:
    if ACTION_EFFECT_BY_KIND[target.action_kind] == SettlementEffect.HISTORY_BLOCKING:
        return DurableFallbackSelection(
            kind=RuntimeSelectionKind.SELECTED_LEAF,
            message_id=message_id,
        )
    header = await uow.durable_action.get_settlement(session_id)
    if header is not None and header.status == RuntimeHistoryStatus.SETTLED:
        if header.selection_kind is None:
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Settled selection is missing")
        return DurableFallbackSelection(
            kind=header.selection_kind,
            message_id=header.selected_message_id,
        )
    existing = await uow.durable_action.get_action(
        DurableActionCorrelation(user_id=user_id, request_correlation_id=request_correlation_id)
    )
    if existing is None:
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Canonical settlement is unavailable")
    return DurableFallbackSelection(
        kind=existing.fallback_selection_kind,
        message_id=existing.fallback_message_id,
    )
