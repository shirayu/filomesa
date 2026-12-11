"""Transactional durable action binding validation, open, and claim."""

import uuid
from typing import NoReturn

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_contract import (
    ACTION_EFFECT_BY_KIND,
    DurableActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionCorrelation,
    DurableActionRecord,
    NewDurableAction,
)
from filomesa.domain.value_objects.durable_action_target import durable_action_target_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState, RuntimeSelectionKind
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    ActionOwnerId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.usecase.chat.durable_action_binding import validate_durable_action_binding


class DurableActionAdmission(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: DurableActionRecord
    claim_won: bool


async def admit_durable_action(
    *,
    uow: UnitOfWorkInterface,
    action_id: ActionId,
    request_correlation_id: RequestCorrelationId,
    session_id: SessionId,
    user_id: UserId,
    target: DurableActionTarget,
    base_revision: SessionRevision,
    opened_revision: SessionRevision,
    fallback_selection_kind: RuntimeSelectionKind,
    fallback_message_id: MessageId | None,
) -> DurableActionAdmission:
    action = NewDurableAction(
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        session_id=session_id,
        user_id=user_id,
        kind=target.action_kind,
        effect=ACTION_EFFECT_BY_KIND[target.action_kind],
        target=target,
        target_digest=durable_action_target_digest(target),
        assistant_message_id=target.assistant_message_id,
        base_revision=base_revision,
        opened_revision=opened_revision,
        fallback_selection_kind=fallback_selection_kind,
        fallback_message_id=fallback_message_id,
    )
    correlation = DurableActionCorrelation(
        user_id=user_id,
        request_correlation_id=request_correlation_id,
    )
    existing = await uow.durable_action.get_action(correlation)
    if existing is not None:
        if not _same_binding(existing, action):
            raise AppException(
                ChatErrorCode.SESSION_REVISION_CONFLICT,
                "Durable action binding conflicts with the existing action",
            )
        return await _classify_existing(uow, action)
    binding = await validate_durable_action_binding(uow=uow, session_id=session_id, target=target)
    if binding.action_kind != action.kind or binding.target_digest != action.target_digest:
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable action binding proof mismatch")
    await _validate_fallback(
        uow,
        session_id,
        fallback_selection_kind,
        fallback_message_id,
    )
    opened = await uow.durable_action.open_action(action)
    if opened is None:
        return await _classify_existing(uow, action)
    return await _claim(uow, opened)


async def _classify_existing(
    uow: UnitOfWorkInterface,
    requested: DurableActionRecord | NewDurableAction,
) -> DurableActionAdmission:
    existing = await uow.durable_action.get_action(
        DurableActionCorrelation(
            user_id=requested.user_id,
            request_correlation_id=requested.request_correlation_id,
        )
    )
    if existing is None or not _same_binding(existing, requested):
        raise AppException(
            ChatErrorCode.SESSION_REVISION_CONFLICT,
            "Another durable action is active for this session",
        )
    if existing.state == DurableActionState.OPEN:
        return await _claim(uow, existing)
    return DurableActionAdmission(action=existing, claim_won=False)


async def _claim(
    uow: UnitOfWorkInterface,
    action: DurableActionRecord,
) -> DurableActionAdmission:
    owner_id: ActionOwnerId = uuid.uuid7()
    claimed = await uow.durable_action.claim_action(
        action_id=action.action_id,
        owner_id=owner_id,
    )
    if claimed is None:
        current = await uow.durable_action.get_action(action.action_id)
        if current is None:
            raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Durable action disappeared")
        return DurableActionAdmission(action=current, claim_won=False)
    return DurableActionAdmission(action=claimed, claim_won=True)


def _same_binding(existing: DurableActionRecord, requested: DurableActionRecord | NewDurableAction) -> bool:
    return (
        existing.request_correlation_id == requested.request_correlation_id
        and existing.session_id == requested.session_id
        and existing.user_id == requested.user_id
        and existing.kind == requested.kind
        and existing.effect == requested.effect
        and existing.target_digest == requested.target_digest
        and existing.assistant_message_id == requested.assistant_message_id
        and existing.base_revision == requested.base_revision
        and existing.opened_revision == requested.opened_revision
        and existing.fallback_selection_kind == requested.fallback_selection_kind
        and existing.fallback_message_id == requested.fallback_message_id
    )


async def _validate_fallback(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    selection_kind: RuntimeSelectionKind,
    fallback_message_id: MessageId | None,
) -> None:
    messages = await uow.chat_message_list.list_session_messages(session_id, 0, None, "asc")
    if selection_kind == RuntimeSelectionKind.EMPTY:
        if fallback_message_id is not None or messages:
            _invalid_binding("empty fallback requires an empty graph")
        return
    if fallback_message_id is None:
        _invalid_binding("selected fallback requires a message")
    identities = {message.id for message in messages}
    if fallback_message_id not in identities:
        _invalid_binding("fallback message does not exist")
    if any(message.parent_chat_message_id == fallback_message_id for message in messages):
        _invalid_binding("fallback message is not a leaf")


def _invalid_binding(message: str) -> NoReturn:
    raise AppException(ValidationErrorCode.FIELD_INVALID, message)
