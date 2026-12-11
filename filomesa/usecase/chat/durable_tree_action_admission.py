"""Tree-stable durable action admission."""

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_contract import DurableActionTarget
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionCorrelation,
    DurableActionRecord,
    DurableFallbackSelection,
)
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.usecase.chat.durable_action_admission import admit_durable_action
from filomesa.usecase.common.chat import get_session_for_user


async def admit_tree_stable_action(
    *,
    uow: UnitOfWorkInterface,
    action_id: ActionId,
    request_correlation_id: RequestCorrelationId,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
    target: DurableActionTarget,
) -> DurableActionRecord:
    async with uow:
        session = await get_session_for_user(uow.chat_session_query, session_id, user_id)
        if session.revision != expected_revision:
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Session revision changed")
        header = await uow.durable_action.get_settlement(session_id)
        existing = await uow.durable_action.get_action(
            DurableActionCorrelation(user_id=user_id, request_correlation_id=request_correlation_id)
        )
        if header is not None and header.status == RuntimeHistoryStatus.SETTLED:
            if header.selection_kind is None:
                raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Settled selection is missing")
            fallback = DurableFallbackSelection(
                kind=header.selection_kind,
                message_id=header.selected_message_id,
            )
        elif existing is not None:
            fallback = DurableFallbackSelection(
                kind=existing.fallback_selection_kind,
                message_id=existing.fallback_message_id,
            )
        else:
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Canonical settlement is unavailable")
        admission = await admit_durable_action(
            uow=uow,
            action_id=action_id,
            request_correlation_id=request_correlation_id,
            session_id=session_id,
            user_id=user_id,
            target=target,
            base_revision=expected_revision,
            opened_revision=expected_revision,
            fallback_selection_kind=fallback.kind,
            fallback_message_id=fallback.message_id,
        )
        if not admission.claim_won:
            raise AppException(
                ChatErrorCode.SESSION_REVISION_CONFLICT,
                "Durable action is already active or terminal",
            )
        await uow.commit()
        return admission.action
