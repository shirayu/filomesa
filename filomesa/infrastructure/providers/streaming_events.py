"""Provider streaming event builders."""

from typing import Any

from openai.types.chat import ChatCompletionChunk

from filomesa.domain.value_objects.chat_stream_event import ModelLoadingEvent

_QUEUE_POSITION_PREFIX = "Queue position: #"


def model_loading_message(chunk: ChatCompletionChunk) -> str | None:
    """Return the provider progress text when a chunk has the loading shape."""
    if not is_model_loading_chunk(chunk):
        return None
    if not chunk.choices:
        return None
    delta: Any = chunk.choices[0].delta
    message = getattr(delta, "reasoning_content", None)
    return message if isinstance(message, str) else None


def is_model_loading_chunk(chunk: ChatCompletionChunk) -> bool:
    """Recognize llama-swap's loading heartbeat.

    The heartbeat has no completion id or model, and each choice carries only
    ``reasoning_content`` with no finish reason. ``object`` is not part of the
    shape because llama-swap v280+ sets it while earlier versions do not.
    """
    if getattr(chunk, "id", None) is not None or getattr(chunk, "model", None) is not None:
        return False
    choices = chunk.choices or []
    return bool(choices) and all(_is_loading_choice(choice) for choice in choices)


def _is_loading_choice(choice: Any) -> bool:
    if getattr(choice, "finish_reason", None) is not None:
        return False
    delta = getattr(choice, "delta", None)
    if delta is None:
        return False
    carried = delta.model_dump(exclude_none=True)
    return set(carried) == {"reasoning_content"} and isinstance(carried["reasoning_content"], str)


def build_model_loading_event(message: str | None) -> ModelLoadingEvent:
    """Build a model-loading progress event from a provider heartbeat."""
    normalized_message = message or ""
    queue_position = _parse_queue_position(normalized_message)
    return ModelLoadingEvent(message=normalized_message, queue_position=queue_position)


def _parse_queue_position(message: str) -> int | None:
    if not message.startswith(_QUEUE_POSITION_PREFIX):
        return None
    candidate = message.removeprefix(_QUEUE_POSITION_PREFIX).split(maxsplit=1)[0]
    try:
        return int(candidate)
    except ValueError:
        return None
