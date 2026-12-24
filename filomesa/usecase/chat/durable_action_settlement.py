"""Durable terminal settlement orchestration."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import NoReturn

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionRecord,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.durable_settlement_contract import (
    assistant_persisted_settlement,
    expiry_settlement,
    fallback_settlement,
)
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionRevision,
)
from filomesa.domain.value_objects.json_types import JsonObject

FALLBACK_SETTLEMENT_MISMATCH_CAUSE = "Durable fallback settlement mismatch"


@asynccontextmanager
async def _fallback_mismatch_fatal_boundary(
    resource_supervisor: RuntimeResourceSupervisorInterface | None,
) -> AsyncGenerator[None]:
    """Hand a fallback-mismatch fatal to the supervisor without publishing its payload.

    Only the fixed `FALLBACK_SETTLEMENT_MISMATCH_CAUSE` identity crosses this boundary;
    the triggering `result`/history payload never reaches the supervisor. The original
    `AppException` still propagates so callers keep failing the in-flight request.
    """
    try:
        yield
    except AppException as error:
        if resource_supervisor is not None and error.message == FALLBACK_SETTLEMENT_MISMATCH_CAUSE:
            resource_supervisor.emit_runtime_resource_fatal(cause=FALLBACK_SETTLEMENT_MISMATCH_CAUSE)
        raise


def persisted_terminal_result(generation_result: GenerationResult | None) -> JsonObject:
    """Describe a persisted answer; ``partial`` means stopped, and a failure is never reported as a stop."""
    result: JsonObject = {
        "status": "persisted",
        "partial": generation_result is not None and generation_result.finish_reason == FinishReason.ABORTED,
    }
    if generation_result is not None and generation_result.failure is not None:
        result["failed"] = True
    return result


async def terminalize_claimed_action(
    *,
    uow: UnitOfWorkInterface,
    action: DurableActionRecord,
    revision: SessionRevision,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: MessageId | None,
    result: JsonObject,
) -> None:
    if action.claim_owner_id is None or action.fence is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Durable action has no claim proof")
    await _validate_terminal_selection(
        uow,
        action,
        revision,
        selection_kind,
        selected_message_id,
    )
    header = await uow.durable_action.get_settlement(action.session_id)
    if header is None or header.status != RuntimeHistoryStatus.UNSETTLED:
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable settlement is not active")
    decision = assistant_persisted_settlement(
        action=action,
        revision=revision,
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
        generation=header.settlement_generation + 1,
        result=result,
    )
    if not await uow.durable_action.terminalize_action(
        action_id=action.action_id,
        owner_id=action.claim_owner_id,
        fence=action.fence,
        opened_revision=action.opened_revision,
        settlement=decision.settlement,
    ):
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable terminal proof was rejected")


async def settle_claimed_action_fallback(
    *,
    uow: UnitOfWorkInterface,
    action: DurableActionRecord,
    result: JsonObject,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> None:
    async with _fallback_mismatch_fatal_boundary(resource_supervisor), uow:
        if action.claim_owner_id is None or action.fence is None:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Durable action has no claim proof")
        await _validate_terminal_selection(
            uow,
            action,
            action.opened_revision,
            action.fallback_selection_kind,
            action.fallback_message_id,
            fallback_mismatch_is_fatal=True,
        )
        header = await uow.durable_action.get_settlement(action.session_id)
        if header is None or header.status != RuntimeHistoryStatus.UNSETTLED:
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable settlement is not active")
        decision = fallback_settlement(
            action=action,
            generation=header.settlement_generation + 1,
            result=result,
        )
        if not await uow.durable_action.terminalize_action(
            action_id=action.action_id,
            owner_id=action.claim_owner_id,
            fence=action.fence,
            opened_revision=action.opened_revision,
            settlement=decision.settlement,
        ):
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable terminal proof was rejected")
        await uow.commit()


async def expire_action_with_fallback(
    *,
    uow: UnitOfWorkInterface,
    action: DurableActionRecord,
    result: JsonObject,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> None:
    async with _fallback_mismatch_fatal_boundary(resource_supervisor), uow:
        await _validate_terminal_selection(
            uow,
            action,
            action.opened_revision,
            action.fallback_selection_kind,
            action.fallback_message_id,
            fallback_mismatch_is_fatal=True,
        )
        header = await uow.durable_action.get_settlement(action.session_id)
        if header is None or header.status != RuntimeHistoryStatus.UNSETTLED:
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable settlement is not active")
        decision = expiry_settlement(
            action=action,
            generation=header.settlement_generation + 1,
            result=result,
        )
        if not await uow.durable_action.expire_action(
            action_id=action.action_id,
            settlement=decision.settlement,
        ):
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable expiry proof was rejected")
        await uow.commit()


async def _validate_terminal_selection(
    uow: UnitOfWorkInterface,
    action: DurableActionRecord,
    revision: SessionRevision,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: MessageId | None,
    fallback_mismatch_is_fatal: bool = False,
) -> None:
    session = await uow.chat_session_query.get_session_by_id_for_user(
        action.user_id,
        action.session_id,
    )
    if session is None:
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Terminal session is no longer available")
    if session.revision != revision:
        _invalid_terminal_selection("Terminal revision does not match", fallback_mismatch_is_fatal)
    messages = await uow.chat_message_list.list_session_messages(action.session_id, 0, None, "asc")
    if selection_kind == RuntimeSelectionKind.EMPTY:
        if selected_message_id is not None or messages:
            _invalid_terminal_selection("Terminal empty selection is invalid", fallback_mismatch_is_fatal)
        return
    if selected_message_id is None:
        _invalid_terminal_selection("Terminal selection is missing", fallback_mismatch_is_fatal)
    identities = {message.id for message in messages}
    if selected_message_id not in identities:
        _invalid_terminal_selection("Terminal selection does not exist", fallback_mismatch_is_fatal)
    if any(message.parent_chat_message_id == selected_message_id for message in messages):
        _invalid_terminal_selection("Terminal selection is not a leaf", fallback_mismatch_is_fatal)


def _invalid_terminal_selection(message: str, fallback_mismatch_is_fatal: bool) -> NoReturn:
    if fallback_mismatch_is_fatal:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, FALLBACK_SETTLEMENT_MISMATCH_CAUSE)
    raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, message)
