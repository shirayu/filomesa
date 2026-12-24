"""Provider streaming event builders."""

from typing import Any

from openai.types.chat import ChatCompletionChunk
from pydantic import TypeAdapter

from filomesa.domain.value_objects.chat_stream_event import ModelLoadingEvent

_QUEUE_POSITION_PREFIX = "Queue position: #"
_MAX_QUEUE_LINE_LENGTH = 64
_JSON_ARRAY_ADAPTER = TypeAdapter(list[object])
_JSON_OBJECT_ADAPTER = TypeAdapter(dict[str, object])


class LlamaSwapLoadingParser:
    """Extract only complete queue positions from bounded llama-swap fragments."""

    def __init__(self) -> None:
        self.queue_position: int | None = None
        self._line = ""
        self._overflow = False

    def consume(self, fragment: str) -> int | None:
        for character in fragment:
            self._consume_character(character)
        return self.queue_position

    def _consume_character(self, character: str) -> None:
        if character == "\n":
            self._line = ""
            self._overflow = False
            return
        if self._overflow:
            return
        if len(self._line) >= _MAX_QUEUE_LINE_LENGTH:
            self._line = ""
            self._overflow = True
            return
        self._line += character
        self._confirm_queue_position()

    def _confirm_queue_position(self) -> None:
        if not self._line.startswith(_QUEUE_POSITION_PREFIX):
            return
        suffix = self._line[len(_QUEUE_POSITION_PREFIX) :]
        digits = suffix.rstrip()
        if digits and digits.isascii() and digits.isdigit() and digits != suffix:
            self.queue_position = int(digits)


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


def has_generation_output(chunk: ChatCompletionChunk) -> bool:
    """Return whether a provider chunk contains user-visible generation output."""
    for choice in chunk.choices:
        delta = _JSON_OBJECT_ADAPTER.validate_python(choice.delta.model_dump(exclude_none=True))
        for field_name in ("content", "reasoning_content", "refusal", "tool_calls", "function_call", "audio"):
            value = delta.get(field_name)
            if isinstance(value, str) and value:
                return True
            if isinstance(value, list) and _JSON_ARRAY_ADAPTER.validate_python(value):
                return True
            if isinstance(value, dict) and _JSON_OBJECT_ADAPTER.validate_python(value):
                return True
    return False


def _is_loading_choice(choice: Any) -> bool:
    if getattr(choice, "finish_reason", None) is not None:
        return False
    delta = getattr(choice, "delta", None)
    if delta is None:
        return False
    carried = delta.model_dump(exclude_none=True)
    return set(carried) == {"reasoning_content"} and isinstance(carried["reasoning_content"], str)


def build_model_loading_event(fragment: str | None, parser: LlamaSwapLoadingParser) -> ModelLoadingEvent:
    """Build a sanitized event while retaining only a confirmed queue position."""
    queue_position = parser.consume(fragment or "")
    return ModelLoadingEvent(queue_position=queue_position)
