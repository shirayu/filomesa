"""Search target for chat message queries."""

from enum import StrEnum


class MessageSearchTarget(StrEnum):
    """Search target for message queries."""

    CONTENT = "content"
    TITLE = "title"
