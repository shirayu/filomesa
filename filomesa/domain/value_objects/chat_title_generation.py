"""User-owned automatic chat title generation settings."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.constants import UserSettingDefaults
from filomesa.domain.value_objects.identifiers import WireModelId


class ChatTitleGenerationSettings(BaseModel):
    """Automatic title generation prompts, model selection, and toggles."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    auto_title_generation_enabled: bool = True
    title_generation_media_enabled: bool = False
    title_generation_model_enabled: bool = False
    title_generation_model_id: WireModelId | None = None
    auto_title_generation_prompt: str = (
        "Generate a concise title for this conversation in English. "
        "Return only the title text without quotes or extra formatting."
    )
    auto_multiple_title_generation_prompt: str = (
        "Generate 5 different concise titles for this conversation in English."
        " Return only the titles, one per line, without quotes, numbering, or extra formatting."
    )
    auto_multiple_title_generation_max_tokens: int = Field(
        default=UserSettingDefaults.DEFAULT_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS,
        ge=UserSettingDefaults.MIN_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS,
        le=UserSettingDefaults.MAX_AUTO_MULTIPLE_TITLE_GENERATION_MAX_TOKENS,
    )
    title_generation_context_max_chars: int = Field(
        default=UserSettingDefaults.DEFAULT_TITLE_GENERATION_CONTEXT_MAX_CHARS,
        ge=UserSettingDefaults.MIN_TITLE_GENERATION_CONTEXT_MAX_CHARS,
        le=UserSettingDefaults.MAX_TITLE_GENERATION_CONTEXT_MAX_CHARS,
    )
