"""Runtime selection updates for save-chat-message persistence."""

from __future__ import annotations

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision


async def initialize_new_session_runtime_selection(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    persisted_messages: list[ChatMessage],
) -> None:
    if not persisted_messages:
        return
    leaf_message_id: MessageId = _last_persisted_message_id(persisted_messages)
    await uow.chat_session_command.initialize_session_runtime_selection(
        session_id,
        leaf_message_id,
    )


async def settle_existing_session_runtime_leaf(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    expected_revision: SessionRevision,
    session_revision: SessionRevision,
    persisted_messages: list[ChatMessage],
) -> None:
    if not persisted_messages:
        return
    leaf_message_id: MessageId = _last_persisted_message_id(persisted_messages)
    await uow.chat_session_command.settle_session_runtime_leaf(
        session_id,
        expected_revision,
        session_revision,
        leaf_message_id,
    )


def _last_persisted_message_id(persisted_messages: list[ChatMessage]) -> MessageId:
    leaf_message_id: MessageId | None = persisted_messages[-1].id
    assert leaf_message_id is not None
    return leaf_message_id
