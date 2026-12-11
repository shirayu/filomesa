"""Model selector settings value objects."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.identifiers import TokenCount, WireModelId


class ContextWindowOverride(BaseModel):
    """Administrator-configured real context window for one wire model ID."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: WireModelId
    context_window_tokens: TokenCount = Field(gt=0)


class ModelSelectorSettings(BaseModel):
    """Settings for model selector UI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    context_window_overrides: list[ContextWindowOverride] = Field(default_factory=lambda: [])

    @model_validator(mode="after")
    def validate_context_window_overrides_unique(self) -> ModelSelectorSettings:
        """Reject duplicate wire model IDs instead of an ambiguous last-write-wins merge."""
        seen: set[WireModelId] = set()
        for override in self.context_window_overrides:
            if override.model_id in seen:
                raise ValueError(f"duplicate context_window_overrides model_id: {override.model_id}")
            seen.add(override.model_id)
        return self

    def context_window_override_map(self) -> dict[WireModelId, TokenCount]:
        """Return the configured overrides keyed by wire model ID for resolver lookup."""
        return {override.model_id: override.context_window_tokens for override in self.context_window_overrides}
