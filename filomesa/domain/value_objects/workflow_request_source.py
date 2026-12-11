"""Request source enums for before_stream_start workflow events."""

from enum import StrEnum


class BeforeStreamStartRequestSourceKind(StrEnum):
    """Request origin discriminator for trigger.chat.before_stream_start."""

    CHAT_INPUT = "chat_input"
    MESSAGE_EDIT = "message_edit"
    MESSAGE_RESEND = "message_resend"
    ASSISTANT_REGENERATE = "assistant_regenerate"
    ASSISTANT_CONTINUE = "assistant_continue"
    CONVERSATION_TITLE_GENERATE = "conversation_title_generate"


class BeforeStreamStartRequestSourceMode(StrEnum):
    """Sub-classifier for request origin when mode detail is required."""

    MANUAL = "manual"
    AUTO = "auto"
