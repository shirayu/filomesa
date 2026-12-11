"""User-owned chat session display settings."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.user_setting_enums import SessionOpenScrollPosition


class ChatSessionDisplaySettings(BaseModel):
    """Session open scroll position and generation/history display toggles."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_open_scroll_position: SessionOpenScrollPosition = SessionOpenScrollPosition.TOP
    show_generation_time: bool = True
    keep_generation_time_after_completion: bool = False
    show_session_message_count: bool = False
    show_session_preview: bool = False
