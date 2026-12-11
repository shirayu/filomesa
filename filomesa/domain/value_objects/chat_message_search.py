"""Domain result values for user-scoped chat message search."""

from pydantic import BaseModel

from filomesa.domain.entities.chat_message import ChatMessage


class CrossSessionChatMessageSearchResult(BaseModel):
    """A session's representative message hit (content or title match) with session context."""

    message: ChatMessage
    session_title: str | None
