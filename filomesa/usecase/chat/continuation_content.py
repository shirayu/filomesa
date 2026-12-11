"""Content helpers for assistant continuation."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from filomesa.domain.services.provider_content import split_provider_content_parts

__all__ = [
    "ContinuationContentMergeResult",
    "merge_continuation_prefix",
    "merge_continuation_prefix_parts",
]


class ContinuationContentMergeResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    content: str
    reasoning: str


def merge_continuation_prefix_parts(prefix: str, provider_content: str) -> ContinuationContentMergeResult:
    """Merge a continuation prefix with provider answer content and extract reasoning."""
    parts = split_provider_content_parts(provider_content)
    if not prefix:
        return ContinuationContentMergeResult(content=parts.answer, reasoning=parts.reasoning)
    if not parts.answer:
        return ContinuationContentMergeResult(content=prefix, reasoning=parts.reasoning)
    overlap = _suffix_prefix_overlap(prefix, parts.answer)
    return ContinuationContentMergeResult(content=f"{prefix}{parts.answer[overlap:]}", reasoning=parts.reasoning)


def merge_continuation_prefix(prefix: str, provider_content: str) -> str:
    """Merge a continuation prefix with provider content, folding boundary overlap once."""
    return merge_continuation_prefix_parts(prefix, provider_content).content


def _suffix_prefix_overlap(text: str, pattern: str) -> int:
    table = _build_prefix_table(pattern)
    matched = 0
    for char in text:
        if matched == len(pattern):
            matched = table[matched - 1]
        while matched > 0 and char != pattern[matched]:
            matched = table[matched - 1]
        if char == pattern[matched]:
            matched += 1
    return matched


def _build_prefix_table(pattern: str) -> list[int]:
    table = [0] * len(pattern)
    matched = 0
    for index in range(1, len(pattern)):
        while matched > 0 and pattern[index] != pattern[matched]:
            matched = table[matched - 1]
        if pattern[index] == pattern[matched]:
            matched += 1
            table[index] = matched
    return table
