"""Helpers for SendChatMessageUseCase."""

from __future__ import annotations

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.usecase.common.chat import get_existing_message_in_session, get_session_for_user


def build_ordered_history(history: list[ChatMessage], message_id: MessageId) -> list[ChatMessage]:
    msg_map = {msg.id: msg for msg in history if msg.id is not None}
    ordered_history: list[ChatMessage] = []
    curr_id: MessageId | None = message_id
    while curr_id is not None:
        curr_msg = msg_map.get(curr_id)
        if curr_msg is None:
            break
        ordered_history.append(curr_msg)
        # lint: primitive-type-exempt - transport boundary representation
        curr_id = curr_msg.parent_chat_message_id

    if not ordered_history:
        return history
    ordered_history.reverse()
    return ordered_history


# lint-ignore: chat-usecase-owner-scope - assistant message ID uniqueness lookup
async def ensure_assistant_message_id_not_used_by_another_session(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    assistant_message_id: MessageId,
) -> None:
    async with uow:
        await get_session_for_user(uow.chat_session_query, session_id, user_id)
        await get_existing_message_in_session(uow, assistant_message_id, session_id)


async def ensure_assistant_message_id_available(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    assistant_message_id: MessageId,
) -> None:
    await ensure_assistant_message_id_not_used_by_another_session(
        uow,
        session_id=session_id,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
    )
