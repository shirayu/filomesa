"""Workflow composer model visibility contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkflowComposerVisibility(BaseModel):
    """Optional literal model ID aliases used only for composer discovery."""

    model_config = ConfigDict(extra="forbid")

    model_id_contains: list[str] = Field(min_length=1)

    @field_validator("model_id_contains")
    @classmethod
    def validate_model_id_contains(cls, value: list[str]) -> list[str]:
        aliases = [alias.strip() for alias in value]
        if any(not alias for alias in aliases):
            raise ValueError("composer model ID aliases must be non-empty")
        if len({alias.lower() for alias in aliases}) != len(aliases):
            raise ValueError("composer model ID aliases must be unique")
        return aliases
