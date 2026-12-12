"""Provider streaming event builders."""

from typing import Any

from openai.types.chat import ChatCompletionChunk

from filomesa.domain.value_objects.chat_stream_event import ModelLoadingEvent

_QUEUE_POSITION_PREFIX = "Queue position: #"
_MAX_QUEUE_LINE_LENGTH = 64


class LlamaSwapLoadingParser:
    """Extract only complete queue positions from bounded llama-swap fragments."""

    def __init__(self) -> None:
        self.queue_position: int | None = None
        self._line = ""
        self._overflow = False

    def consume(self, fragment: str) -> int | None:
        for character in fragment:
            if character == "\n":
                self._line = ""
                self._overflow = False
                continue
            if self._overflow:
                continue
            if len(self._line) >= _MAX_QUEUE_LINE_LENGTH:
                self._line = ""
                self._overflow = True
                continue
            self._line += character
            if self._line.startswith(_QUEUE_POSITION_PREFIX):
                suffix = self._line[len(_QUEUE_POSITION_PREFIX) :]
                digits = suffix.rstrip()
                if digits and digits.isdecimal() and digits != suffix:
                    position = int(digits)
                    if position >= 0:
                        self.queue_position = position
        return self.queue_position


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


def build_model_loading_event(fragment: str | None, parser: LlamaSwapLoadingParser) -> ModelLoadingEvent:
    """Build a sanitized event while retaining only a confirmed queue position."""
    queue_position = parser.consume(fragment or "")
    return ModelLoadingEvent(queue_position=queue_position)
