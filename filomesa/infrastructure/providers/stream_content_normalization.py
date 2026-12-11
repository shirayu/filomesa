"""Normalize provider content while preserving held text for partial persistence."""

from filomesa.domain.services.provider_content import ProviderContentStreamNormalizer
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent, StreamChoice, StreamDelta


class ProviderContentStreamState:
    """Normalize leading tagged reasoning and expose unresolved text to stream owners."""

    def __init__(self) -> None:
        self._normalizers: dict[int, ProviderContentStreamNormalizer] = {}
        self._last_event: ProviderChunkEvent | None = None

    def normalize(self, event: ProviderChunkEvent) -> ProviderChunkEvent:
        choices = [self._normalize_choice(choice) for choice in event.choices]
        pending = "".join(normalizer.pending_content for normalizer in self._normalizers.values())
        normalized = event.model_copy(update={"choices": choices, "pending_content": pending})
        self._last_event = normalized
        return normalized

    def finish(self) -> ProviderChunkEvent | None:
        if self._last_event is None:
            return None

        choices = [
            StreamChoice(index=index, delta=StreamDelta(content=parts.answer))
            for index, normalizer in self._normalizers.items()
            if (parts := normalizer.finish()).answer
        ]
        self._normalizers.clear()
        if not choices:
            self._last_event = self._last_event.model_copy(update={"pending_content": ""})
            return None

        final_event = self._last_event.model_copy(update={"choices": choices, "pending_content": ""})
        self._last_event = final_event
        return final_event

    def _normalize_choice(self, choice: StreamChoice) -> StreamChoice:
        normalizer = self._normalizers.setdefault(choice.index, ProviderContentStreamNormalizer())
        parts = normalizer.feed(choice.delta.content or "")
        updates: dict[str, object] = {}
        if parts.answer != choice.delta.content:
            updates["content"] = parts.answer or None
        if parts.reasoning:
            updates["reasoning_content"] = f"{choice.delta.reasoning_content or ''}{parts.reasoning}"
        delta = choice.delta.model_copy(update=updates) if updates else choice.delta
        return choice.model_copy(update={"delta": delta})
