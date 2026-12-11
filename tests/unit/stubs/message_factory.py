"""Test helpers for constructing ChatMessage entities."""

import uuid

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from tests.factories import validate_message_id

_UNSET: object = object()


def make_text_message(
    role: MessageRole,
    text: str,
    *,
    message_id: MessageId | None | object = _UNSET,
    session_id: SessionId | None = None,
    user_id: UserId | None = None,
) -> ChatMessage:
    """Create a ChatMessage with a single TextPart.

    message_id defaults to a newly generated UUID. Pass message_id=None explicitly to get id=None.
    """
    if message_id is _UNSET:
        message_id = uuid.uuid4()
    else:
        message_id = None if message_id is None else validate_message_id(message_id)
    return ChatMessage(
        id=message_id,
        role=role,
        parts=[TextPart(type=ContentPartType.TEXT, text=text)],
        session_id=session_id,
        user_id=user_id,
    )


def make_user_message(text: str, **kwargs: object) -> ChatMessage:
    return make_text_message(MessageRole.USER, text, **kwargs)  # pyright: ignore[reportArgumentType]  # sentinel default propagated through **kwargs


def make_assistant_message(text: str, **kwargs: object) -> ChatMessage:
    return make_text_message(MessageRole.ASSISTANT, text, **kwargs)  # pyright: ignore[reportArgumentType]  # sentinel default propagated through **kwargs
