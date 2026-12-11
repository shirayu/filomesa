"""User-owned pinned composer generation control display settings."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.chat_params import ChatParameterKey


class ChatParameterViewSettings(BaseModel):
    """User-level pinned control visibility and ordering for the chat composer.

    ``pinned_parameters`` stores the display order of model generation
    parameters. ``history_range_pinned`` controls visibility of the
    session-scoped conversation history control. Neither stores control values
    or session overrides.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", use_enum_values=True)

    pinned_parameters: list[ChatParameterKey] = Field(
        default_factory=list[ChatParameterKey], max_length=len(ChatParameterKey)
    )
    history_range_pinned: bool = False

    @model_validator(mode="after")
    def validate_no_duplicates(self) -> ChatParameterViewSettings:
        """Reject duplicate parameter keys since order is a per-key placement."""
        if len(set(self.pinned_parameters)) != len(self.pinned_parameters):
            raise ValueError("pinned_parameters must not contain duplicates")
        return self
