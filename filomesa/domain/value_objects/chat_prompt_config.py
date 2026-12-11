"""Chat prompt configuration value objects."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class HistoryMessageSelection(StrEnum):
    """Request-time history selection policies beyond message-count slicing."""

    COMPLETED_USER_ASSISTANT_PAIRS = "completed_user_assistant_pairs"


class ChatPromptTemplate(BaseModel):
    """Prompt template definitions applied around system/user/assistant messages."""

    model_config = ConfigDict(frozen=True)

    before_system: str = ""
    after_system: str = ""
    before_user: str = ""
    after_user: str = ""
    before_assistant: str = ""


class ChatPromptConfig(BaseModel):
    """Extended prompt configuration shared between backend and frontend."""

    model_config = ConfigDict(frozen=True)

    history_message_count: int | None = Field(default=None, ge=0)
    history_message_selection: HistoryMessageSelection | None = None
    manual_prompt_template: ChatPromptTemplate | None = None
