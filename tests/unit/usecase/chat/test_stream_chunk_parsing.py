"""Tests for typed provider event projections used by stream persistence."""

from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent, StreamChoice, StreamDelta
from filomesa.usecase.chat.stream_chunk_parsing import extract_assistant_deltas_from_stream_chunk


def test_extract_assistant_deltas_from_provider_event() -> None:
    event = ProviderChunkEvent(
        id="chunk-1",
        object="chat.completion.chunk",
        created=1,
        model="test-model",
        choices=[
            StreamChoice(
                index=0,
                delta=StreamDelta(content="Answer", reasoning_content="Plan"),
            )
        ],
    )

    assert extract_assistant_deltas_from_stream_chunk(event) == ("Answer", "Plan")
