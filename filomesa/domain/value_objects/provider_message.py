"""Provider-bound message values.

These values are transient: they carry resolved media bytes to a provider adapter and are
never persisted or exposed through API schemas. Persisted ``ChatMessage`` parts stay
asset references; use cases convert them into these values at one point before the
provider call.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    DocumentPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
    UnknownPart,
)
from filomesa.domain.value_objects.content_part_operations import extract_search_text
from filomesa.domain.value_objects.message_role import MessageRole


class ProviderImagePart(BaseModel):
    """Image bytes resolved for one provider request."""

    model_config = ConfigDict(frozen=True)

    data: bytes
    content_type: str


class ProviderAudioPart(BaseModel):
    """Input audio bytes resolved for one provider request."""

    model_config = ConfigDict(frozen=True)

    data: bytes
    content_type: str


ProviderMessagePart = (
    TextPart
    | TextAttachmentPart
    | OutputAudioPart
    | DocumentPart
    | ReasoningPart
    | UnknownPart
    | ProviderImagePart
    | ProviderAudioPart
)
"""Persisted non-media parts pass through unchanged; media is represented only by resolved provider parts."""


class ProviderMessage(BaseModel):
    """One provider-bound message. Not persisted."""

    model_config = ConfigDict(extra="forbid")

    role: MessageRole
    # lint: primitive-type-exempt - provider payload text, not the search-index SearchIndexText value
    text_content: str = ""
    parts: list[ProviderMessagePart] = Field(default_factory=list[ProviderMessagePart])

    @model_validator(mode="after")
    def _complete_text_and_parts(self) -> Self:
        """Text-only construction builds the text part; part-only construction derives ``text_content``."""
        if not self.parts:
            self.parts = [TextPart(type=ContentPartType.TEXT, text=self.text_content)]
        elif not self.text_content:
            text_parts = [part for part in self.parts if isinstance(part, TextPart | TextAttachmentPart)]
            self.text_content = extract_search_text(text_parts)
        return self
