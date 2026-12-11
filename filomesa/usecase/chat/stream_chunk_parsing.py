"""Typed provider event projections used by stream persistence."""

from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent


def extract_assistant_deltas_from_stream_chunk(chunk: ProviderChunkEvent) -> tuple[str, str]:
    """Extract answer and reasoning deltas without decoding transport framing."""
    content = "".join(choice.delta.content or "" for choice in chunk.choices)
    reasoning = "".join(choice.delta.reasoning_content or "" for choice in chunk.choices)
    return content, reasoning
