"""DB-owned durable action target binding validation."""

from typing import NoReturn

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_contract import (
    ContinueActionTarget,
    DurableActionTarget,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_target import durable_action_target_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole


class ValidatedDurableActionBinding(BaseModel):
    """Proof produced only after a complete target is checked against DB state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action_kind: DurableActionKind
    target_digest: str


async def validate_durable_action_binding(
    *,
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    target: DurableActionTarget,
) -> ValidatedDurableActionBinding:
    """Validate all target variants against the canonical message graph."""
    _require_distinct_target_identities(target)
    if await uow.chat_message_by_id_query.get_message_in_session(session_id, target.assistant_message_id) is not None:
        _invalid_binding("assistant message identity is already persisted")
    if await uow.chat_message_by_id_query.get_message_by_id(target.assistant_message_id) is not None:
        _invalid_binding("assistant message identity is already persisted")

    if isinstance(target, SendActionTarget):
        await _validate_send(uow, session_id, target)
    elif isinstance(target, EditSubmitActionTarget):
        await _validate_history_rewrite(uow, session_id, target, "edit")
    elif isinstance(target, ResendActionTarget):
        await _validate_history_rewrite(uow, session_id, target, "resend")
    elif isinstance(target, RegenerateActionTarget):
        await _validate_regenerate(uow, session_id, target)
    else:
        await _validate_continue(uow, session_id, target)

    return ValidatedDurableActionBinding(
        action_kind=target.action_kind,
        target_digest=durable_action_target_digest(target),
    )


async def _validate_send(uow: UnitOfWorkInterface, session_id: SessionId, target: SendActionTarget) -> None:
    message = await _required_message(uow, session_id, target.user_message_id)
    _require_role(message, MessageRole.USER)
    if message.parent_chat_message_id != target.parent_message_id:
        _invalid_binding("send parent binding does not match")
    await _validate_optional_parent(uow, session_id, target.parent_message_id)


async def _validate_history_rewrite(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    target: EditSubmitActionTarget | ResendActionTarget,
    label: str,
) -> None:
    source = await _required_message(uow, session_id, target.source_user_message_id)
    new_message = await _required_message(
        uow,
        session_id,
        target.edited_user_message_id if isinstance(target, EditSubmitActionTarget) else target.resent_user_message_id,
    )
    _require_role(source, MessageRole.USER)
    _require_role(new_message, MessageRole.USER)
    if source.parent_chat_message_id != target.parent_message_id:
        _invalid_binding(f"{label} source parent binding does not match")
    if new_message.parent_chat_message_id != target.parent_message_id:
        _invalid_binding(f"{label} new user parent binding does not match")
    await _validate_optional_parent(uow, session_id, target.parent_message_id, MessageRole.ASSISTANT)


async def _validate_regenerate(uow: UnitOfWorkInterface, session_id: SessionId, target: RegenerateActionTarget) -> None:
    source = await _required_message(uow, session_id, target.source_assistant_message_id)
    parent = await _required_message(uow, session_id, target.parent_user_message_id)
    _require_role(source, MessageRole.ASSISTANT)
    _require_role(parent, MessageRole.USER)
    if source.parent_chat_message_id != target.parent_user_message_id:
        _invalid_binding("regenerate parent binding does not match")


async def _validate_continue(uow: UnitOfWorkInterface, session_id: SessionId, target: ContinueActionTarget) -> None:
    source = await _required_message(uow, session_id, target.source_assistant_message_id)
    _require_role(source, MessageRole.ASSISTANT)
    if source.parent_chat_message_id != target.parent_message_id:
        _invalid_binding("continue parent binding does not match")
    await _validate_optional_parent(uow, session_id, target.parent_message_id, MessageRole.USER)


async def _validate_optional_parent(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    parent_message_id: MessageId | None,
    role: MessageRole | None = None,
) -> None:
    if parent_message_id is not None:
        parent = await _required_message(uow, session_id, parent_message_id)
        if role is not None:
            _require_role(parent, role)


def _require_distinct_target_identities(target: DurableActionTarget) -> None:
    excluded = {"action_kind", "delete_source", "edited_content_digest"}
    identities = [value for name, value in target if name not in excluded and value is not None]
    if len(identities) != len(set(identities)):
        _invalid_binding("durable target message identities must be distinct")


async def _required_message(uow: UnitOfWorkInterface, session_id: SessionId, message_id: MessageId) -> ChatMessage:
    message = await uow.chat_message_by_id_query.get_message_in_session(session_id, message_id)
    if message is None:
        _invalid_binding("durable target message is not in the session")
    return message


def _require_role(message: ChatMessage, role: MessageRole) -> None:
    if message.role != role:
        _invalid_binding("durable target message role does not match")


def _invalid_binding(message: str) -> NoReturn:
    raise AppException(ValidationErrorCode.FIELD_INVALID, message)
