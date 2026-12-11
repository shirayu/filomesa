"""Normalization helpers for provider content envelopes."""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

__all__ = [
    "NormalizedDeltaText",
    "ProviderContentStreamNormalizer",
    "ProviderContentParts",
    "ProviderReasoningTag",
    "normalize_delta_text",
    "split_provider_content_parts",
]


class ProviderContentParts(BaseModel):
    model_config = ConfigDict(frozen=True)

    """Answer and content-level reasoning extracted from one provider value."""

    answer: str
    reasoning: str


class NormalizedDeltaText(BaseModel):
    model_config = ConfigDict(frozen=True)

    """Canonical answer and reasoning text for one delta or message."""

    content: str | None
    reasoning: str | None


class ProviderReasoningTag(StrEnum):
    THINK = "think"
    THOUGHT = "thought"

    @property
    def opening(self) -> str:
        return f"<{self.value}>"

    @property
    def closing(self) -> str:
        return f"</{self.value}>"


class ProviderContentStreamNormalizer:
    """Split leading tagged reasoning incrementally across provider chunk boundaries."""

    def __init__(self) -> None:
        self._at_leading_position = True
        self._active_tag: ProviderReasoningTag | None = None
        self._pending = ""

    @property
    def pending_content(self) -> str:
        """Return text held until a possible leading reasoning block is resolved."""
        if self._active_tag is not None:
            return f"{self._active_tag.opening}{self._pending}"
        return self._pending

    def feed(self, text: str) -> ProviderContentParts:
        content: list[str] = []
        reasoning: list[str] = []
        remaining: str | None = f"{self._pending}{text}"
        self._pending = ""

        while remaining:
            if self._active_tag is not None:
                remaining = self._consume_active_block(remaining, reasoning)
            elif self._at_leading_position:
                remaining = self._consume_leading_text(remaining, content)
            else:
                content.append(remaining)
                break

            if remaining is None:
                break

        return ProviderContentParts(answer="".join(content), reasoning="".join(reasoning))

    def _consume_active_block(self, text: str, reasoning: list[str]) -> str | None:
        assert self._active_tag is not None
        close = self._active_tag.closing
        close_start = text.find(close)
        if close_start == -1:
            self._pending = text
            return None
        reasoning.append(text[:close_start])
        self._active_tag = None
        return text[close_start + len(close) :]

    def _consume_leading_text(self, text: str, content: list[str]) -> str | None:
        tag = next((candidate for candidate in ProviderReasoningTag if text.startswith(candidate.opening)), None)
        if tag is not None:
            self._active_tag = tag
            self._pending = ""
            return text[len(tag.opening) :]
        if any(candidate.opening.startswith(text) for candidate in ProviderReasoningTag):
            self._pending = text
            return None
        content.append(text)
        self._at_leading_position = False
        return None

    def finish(self) -> ProviderContentParts:
        """Release any incomplete opening candidate or unclosed block as answer text."""
        pending = self.pending_content
        self._pending = ""
        self._active_tag = None
        self._at_leading_position = False
        return ProviderContentParts(answer=pending, reasoning="")


def normalize_delta_text(
    *,
    answer_parts: Sequence[str],
    reasoning_parts: Sequence[str],
    reasoning_candidates: Sequence[str | None],
    refusal: str | None = None,
) -> NormalizedDeltaText:
    """Merge provider-neutral text pieces into the canonical content/reasoning pair.

    ``answer_parts`` are concatenated; no parts means no content. A refusal is the content fallback
    when the answer is empty. Reasoning is the first non-empty entry of ``reasoning_candidates``
    (ordered by priority, never concatenated), falling back to the concatenation of
    ``reasoning_parts``.
    """
    content = "".join(answer_parts) if answer_parts else None
    if not content and refusal:
        content = refusal
    reasoning = next((candidate for candidate in reasoning_candidates if candidate), None)
    if reasoning is None:
        joined = "".join(reasoning_parts)
        reasoning = joined or None
    return NormalizedDeltaText(content=content, reasoning=reasoning)


def split_provider_content_parts(provider_content: str) -> ProviderContentParts:
    """Split leading content-level reasoning from provider answer text."""
    reasoning, answer = _split_leading_think_reasoning(provider_content)
    return ProviderContentParts(answer=answer, reasoning=reasoning)


def _split_leading_think_reasoning(content: str) -> tuple[str, str]:
    normalizer = ProviderContentStreamNormalizer()
    parts = normalizer.feed(content)
    final = normalizer.finish()
    return f"{parts.reasoning}{final.reasoning}", f"{parts.answer}{final.answer}"
