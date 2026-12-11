"""Utilities for reasoning content extraction in streaming flows."""

from __future__ import annotations

from openai.types.chat import ChatCompletionChunk


def extract_content_and_reasoning_delta(chunk: ChatCompletionChunk) -> tuple[str | None, str | None]:
    """Extract content and reasoning deltas from a chunk."""
    if not chunk.choices:
        return None, None
    delta = chunk.choices[0].delta
    content_delta = delta.content
    reasoning_delta = getattr(delta, "reasoning_content", None)
    if isinstance(reasoning_delta, str):
        return content_delta, reasoning_delta
    try:
        dumped_delta = delta.model_dump(exclude_none=True)
    except Exception:
        return content_delta, None
    raw_reasoning_delta = dumped_delta.get("reasoning_content")
    return content_delta, raw_reasoning_delta if isinstance(raw_reasoning_delta, str) else None
